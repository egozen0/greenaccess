# -*- coding: utf-8 -*-
"""
GreenAccess – Web CBS Tabanlı Kentsel Yeşil Alan Erişilebilirlik ve Yeterlilik Analizi
QGIS analiz betiği (QGIS 3.34+ / Python Console → Editor → Çalıştır)

Girdi  : GreenAccess/data/*.geojson  (Overpass Turbo'dan indirilen OSM verileri)
Çıktı  : GreenAccess/sonuclar/greenaccess.gpkg   (tüm analiz katmanları, EPSG:5254)
         GreenAccess/sonuclar/mahalle_ozet.csv   (mahalle karşılaştırma tablosu)
         GreenAccess/sonuclar/parklar.csv        (park listesi)
         GreenAccess/web/data/*.js               (Leaflet için GeoJSON, EPSG:4326)

Adımlar:
  1) Mahalle sınırları → çalışma alanı (Abbasağa + 4 sınır komşusu)
  2) Yeşil alanların sınıflandırılması (kamusal park / kısıtlı erişim / koru / çim / mezarlık)
  3) Park alanlarının hesaplanması
  4) 300 m ve 500 m tampon (buffer) analizi
  5) Yerleşim hücreleri (50 m altıgen grid) ve OSM binaları için
     a) kuş uçuşu mesafe  b) yol ağı üzerinden yürüme mesafesi (Dijkstra)
  6) Mahalle bazında yeterlilik: kişi başı park alanı (TÜİK ADNKS 2025)
  7) Dışa aktarma (GeoPackage, CSV, Web için GeoJSON)
"""
import os, re, csv, json, math
from qgis.core import (QgsProject, QgsVectorLayer, QgsFeature, QgsField, QgsFields, QgsGeometry,
                       QgsPointXY, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                       QgsSpatialIndex, QgsVectorFileWriter, QgsWkbTypes, QgsFeatureRequest,
                       QgsProcessingFeedback, QgsCoordinateTransformContext)
from qgis.analysis import (QgsVectorLayerDirector, QgsNetworkDistanceStrategy,
                           QgsGraphBuilder, QgsGraphAnalyzer)
from qgis.PyQt.QtCore import QVariant
import processing

# ----------------------------------------------------------------------------- AYARLAR
BASE = r'C:\Users\egozen0\Documents\GreenAccess'
if not os.path.isdir(BASE):                       # (test ortamı için)
    BASE = os.environ.get('GREENACCESS_BASE', os.getcwd())
DATA = os.path.join(BASE, 'data')
OUT = os.path.join(BASE, 'sonuclar')
WEB = os.path.join(BASE, 'web', 'data')
for d in (OUT, WEB):
    os.makedirs(d, exist_ok=True)
GPKG = os.path.join(OUT, 'greenaccess.gpkg')

CRS_M = QgsCoordinateReferenceSystem('EPSG:5254')   # TUREF / TM30 (metre)
CRS_W = QgsCoordinateReferenceSystem('EPSG:4326')   # WGS84 (web)

CALISMA_MAHALLELERI = ['Abbasağa Mahallesi', 'Türkali Mahallesi', 'Cihannüma Mahallesi',
                       'Dikilitaş Mahallesi', 'Yıldız Mahallesi']
# TÜİK ADNKS 2025 (31.12.2025) mahalle nüfusları
NUFUS_2025 = {'Abbasağa Mahallesi': 4054, 'Türkali Mahallesi': 9618, 'Cihannüma Mahallesi': 3405,
              'Dikilitaş Mahallesi': 14642, 'Yıldız Mahallesi': 4635}
STANDART_M2_KISI = 10.0      # Mekânsal Planlar Yapım Yönetmeliği: kişi başı 10 m² aktif yeşil alan
ESIK_1, ESIK_2 = 300.0, 500.0
WHO_MIN_HA = 0.5             # WHO/EURO (2016): ≥0,5 ha kamusal yeşil alan, 300 m kuş uçuşu
GRID_ARALIK = 50.0           # altıgen grid aralığı (m)
GIRIS_ARALIK = 20.0          # park sınırı boyunca erişim noktası aralığı (m)

YURUNMEZ_YOLLAR = ('motorway', 'motorway_link', 'trunk', 'trunk_link', 'busway', 'bus_guideway')
SARAY_DESENI = re.compile(r'(saray|kas[ıi]r|kasr|hasbah)', re.IGNORECASE)

fb = QgsProcessingFeedback()
CTX = QgsProject.instance().transformContext()


def log(msg):
    print('[GreenAccess] ' + msg)


# ----------------------------------------------------------------------------- YARDIMCILAR
def katman_yukle(dosya, geomtip, ad, alanlar):
    """GeoJSON'dan belirli geometri tipini yükler, yalnızca gerekli alanları (metin olarak) alır,
    EPSG:5254'e dönüştürür ve geometrileri onarır."""
    yol = os.path.join(DATA, dosya) + '|geometrytype=' + geomtip
    kaynak = QgsVectorLayer(yol, ad, 'ogr')
    if not kaynak.isValid():
        raise RuntimeError('Katman açılamadı: ' + yol)
    tip = {'Polygon': 'MultiPolygon', 'LineString': 'MultiLineString', 'Point': 'Point'}[geomtip]
    hedef = QgsVectorLayer('%s?crs=EPSG:5254' % tip, ad, 'memory')
    hedef.dataProvider().addAttributes([QgsField(a, QVariant.String) for a in alanlar])
    hedef.updateFields()
    ct = QgsCoordinateTransform(kaynak.crs(), CRS_M, CTX)
    mevcut = [a for a in alanlar if kaynak.fields().indexOf(a) >= 0]
    yeni = []
    for f in kaynak.getFeatures():
        g = QgsGeometry(f.geometry())
        if g.isNull() or g.isEmpty():
            continue
        g.transform(ct)
        if not g.isGeosValid():
            g = g.makeValid()
            if geomtip == 'Polygon':
                g = g.convertToType(QgsWkbTypes.PolygonGeometry, True) or g
        if tip != 'Point':
            g.convertToMultiType()
        nf = QgsFeature(hedef.fields())
        nf.setGeometry(g)
        nf.setAttributes([deger(f, a) if a in mevcut else None for a in alanlar])
        yeni.append(nf)
    hedef.dataProvider().addFeatures(yeni)
    hedef.updateExtents()
    return hedef


def bellek_katmani(ad, geomtip, alanlar):
    lyr = QgsVectorLayer('%s?crs=EPSG:5254' % geomtip, ad, 'memory')
    pr = lyr.dataProvider()
    pr.addAttributes(alanlar)
    lyr.updateFields()
    return lyr


def alan(ad, tip):
    return QgsField(ad, {'s': QVariant.String, 'd': QVariant.Double, 'i': QVariant.Int}[tip])


def deger(f, ad):
    i = f.fields().indexOf(ad)
    if i < 0:
        return None
    v = f[ad]
    if v is None or str(v) in ('', 'NULL'):
        return None
    return str(v)


def gpkg_yaz(lyr, katman_adi):
    opt = QgsVectorFileWriter.SaveVectorOptions()
    opt.driverName = 'GPKG'
    opt.layerName = katman_adi
    opt.fileEncoding = 'UTF-8'
    opt.actionOnExistingFile = (QgsVectorFileWriter.CreateOrOverwriteLayer if os.path.exists(GPKG)
                                else QgsVectorFileWriter.CreateOrOverwriteFile)
    err = QgsVectorFileWriter.writeAsVectorFormatV3(lyr, GPKG, CTX, opt)
    if err[0] != QgsVectorFileWriter.NoError:
        raise RuntimeError('GPKG yazılamadı (%s): %s' % (katman_adi, err))


def web_yaz(lyr, js_adi, degisken, hassasiyet=6, alanlar=None):
    """Katmanı WGS84 GeoJSON olarak yazar ve Leaflet için 'var X = {...};' biçiminde .js dosyası üretir."""
    gj = os.path.join(WEB, js_adi + '.geojson')
    opt = QgsVectorFileWriter.SaveVectorOptions()
    opt.driverName = 'GeoJSON'
    opt.fileEncoding = 'UTF-8'
    opt.ct = QgsCoordinateTransform(lyr.crs(), CRS_W, CTX)
    opt.layerOptions = ['COORDINATE_PRECISION=%d' % hassasiyet, 'RFC7946=YES', 'WRITE_BBOX=NO']
    if alanlar:
        opt.attributes = [lyr.fields().indexOf(a) for a in alanlar if lyr.fields().indexOf(a) >= 0]
    if os.path.exists(gj):
        os.remove(gj)
    err = QgsVectorFileWriter.writeAsVectorFormatV3(lyr, gj, CTX, opt)
    if err[0] != QgsVectorFileWriter.NoError:
        raise RuntimeError('GeoJSON yazılamadı (%s): %s' % (js_adi, err))
    with open(gj, encoding='utf-8') as fh:
        veri = json.load(fh)
    veri.pop('name', None)
    with open(os.path.join(WEB, js_adi + '.js'), 'w', encoding='utf-8') as fh:
        fh.write('var %s = ' % degisken)
        json.dump(veri, fh, ensure_ascii=False, separators=(',', ':'))
        fh.write(';\n')
    os.remove(gj)


def en_yakin_mesafe(geom, index, geoms, k=12):
    """Bir geometriden en yakın poligona kuş uçuşu mesafe (içindeyse 0)."""
    p = geom.centroid().asPoint() if geom.type() != QgsWkbTypes.PointGeometry else geom.asPoint()
    adaylar = index.nearestNeighbor(QgsPointXY(p), k)
    best, best_id = float('inf'), None
    for fid in adaylar:
        d = geoms[fid].distance(geom)
        if d < best:
            best, best_id = d, fid
    return best, best_id


def sinif(d):
    if d is None or d == float('inf'):
        return 'Erişim yok'
    if d <= ESIK_1:
        return 'Yüksek (≤300 m)'
    if d <= ESIK_2:
        return 'Orta (300–500 m)'
    return 'Düşük (>500 m)'


def sinif_kodu(d):
    if d is None or d == float('inf'):
        return 4
    return 1 if d <= ESIK_1 else (2 if d <= ESIK_2 else 3)


# ============================================================================ 1) MAHALLELER
log('1/7 Mahalle sınırları yükleniyor...')
mah_tum = katman_yukle('mahalleler.geojson', 'Polygon', 'mahalleler_besiktas', ['@id', 'name'])
mah = bellek_katmani('calisma_mahalleleri', 'MultiPolygon',
                     [alan('mahalle', 's'), alan('osm_id', 's'), alan('alan_ha', 'd'), alan('nufus_2025', 'i')])
feats = []
for f in mah_tum.getFeatures():
    ad = deger(f, 'name')
    if ad in CALISMA_MAHALLELERI:
        nf = QgsFeature(mah.fields())
        g = QgsGeometry(f.geometry()); g.convertToMultiType()
        nf.setGeometry(g)
        nf.setAttributes([ad, deger(f, '@id') or deger(f, 'id'), round(g.area() / 1e4, 2), NUFUS_2025[ad]])
        feats.append(nf)
mah.dataProvider().addFeatures(feats); mah.updateExtents()
assert mah.featureCount() == 5, 'Çalışma mahalleleri bulunamadı!'
MAH_GEOM = {f['mahalle']: QgsGeometry(f.geometry()) for f in mah.getFeatures()}
CALISMA_ALANI = QgsGeometry.unaryUnion(list(MAH_GEOM.values()))
cal = bellek_katmani('calisma_alani', 'MultiPolygon', [alan('ad', 's'), alan('alan_ha', 'd')])
nf = QgsFeature(cal.fields()); g = QgsGeometry(CALISMA_ALANI); g.convertToMultiType(); nf.setGeometry(g)
nf.setAttributes(['Abbasağa ve sınır komşuları', round(g.area() / 1e4, 2)])
cal.dataProvider().addFeatures([nf]); cal.updateExtents()
log('   Çalışma alanı: %.1f ha' % (CALISMA_ALANI.area() / 1e4))


def mahalle_bul(geom):
    """Geometrinin (merkezinin) düştüğü çalışma mahallesi."""
    c = geom.pointOnSurface()
    for ad, mg in MAH_GEOM.items():
        if mg.contains(c):
            return ad
    return None


# ============================================================================ 2) YEŞİL ALAN SINIFLAMASI
log('2/7 Yeşil alanlar sınıflandırılıyor...')
yesil_ham = katman_yukle('yesil_alanlar.geojson', 'Polygon', 'yesil_alanlar_ham',
                         ['@id', 'name', 'leisure', 'landuse', 'natural', 'operator', 'access'])
KAMUSAL = ('park', 'playground', 'recreation_ground', 'dog_park')
KORU = ('forest', 'wood', 'scrub')
CIM = ('grass', 'grassland', 'meadow', 'heath', 'village_green')

# önce saray/kasır alanlarını bul (içlerindeki park poligonları da kısıtlı sayılacak)
saray_geoms = []
for f in yesil_ham.getFeatures():
    ad = deger(f, 'name') or ''
    op = deger(f, 'operator') or ''
    if SARAY_DESENI.search(ad) or 'Milli Saraylar' in op:
        saray_geoms.append(QgsGeometry(f.geometry()))
SARAY_BIRLESIK = QgsGeometry.unaryUnion(saray_geoms) if saray_geoms else QgsGeometry()

yesil = bellek_katmani('yesil_alanlar', 'MultiPolygon',
                       [alan('osm_id', 's'), alan('ad', 's'), alan('osm_etiket', 's'), alan('sinif', 's'),
                        alan('sinif_kod', 'i'), alan('alan_m2', 'd'), alan('mahalle', 's'), alan('not', 's')])
feats = []
for f in yesil_ham.getFeatures():
    lei, lu, nat = deger(f, 'leisure'), deger(f, 'landuse'), deger(f, 'natural')
    etiket = 'leisure=%s' % lei if lei else ('landuse=%s' % lu if lu else ('natural=%s' % nat if nat else ''))
    ad = deger(f, 'name')
    op = deger(f, 'operator') or ''
    acc = deger(f, 'access') or ''
    g = QgsGeometry(f.geometry())
    not_ = ''
    saray_ici = (not SARAY_BIRLESIK.isEmpty()) and SARAY_BIRLESIK.contains(g.pointOnSurface())
    if (ad and SARAY_DESENI.search(ad)) or 'Milli Saraylar' in op or saray_ici:
        s, k = 'Saray/kasır bahçesi (kısıtlı erişim)', 2
        not_ = 'Milli Saraylar yönetiminde; ücretli/saatli giriş'
    elif lei in KAMUSAL and acc not in ('private', 'no', 'customers'):
        s, k = 'Kamusal park / oyun alanı', 1
    elif lei == 'garden':
        s, k = 'Bahçe (erişimi belirsiz)', 3
    elif lu == 'cemetery':
        s, k = 'Mezarlık', 6
    elif (lu in KORU) or (nat in KORU):
        s, k = 'Koru / ağaçlık alan', 4
    elif (lu in CIM) or (nat in CIM) or (lu == 'recreation_ground'):
        s, k = 'Çim / diğer yeşil örtü', 5
    else:
        continue                                   # (örn. natural=water)
    g.convertToMultiType()
    nf = QgsFeature(yesil.fields()); nf.setGeometry(g)
    nf.setAttributes([deger(f, '@id') or deger(f, 'id'), ad, etiket, s, k, round(g.area(), 1),
                      mahalle_bul(g), not_])
    feats.append(nf)
yesil.dataProvider().addFeatures(feats); yesil.updateExtents()
log('   %d yeşil alan poligonu sınıflandırıldı' % yesil.featureCount())

# ============================================================================ 3) PARKLAR
log('3/7 Kamusal parklar hazırlanıyor (iç içe poligonlar birleştiriliyor)...')
park_ham = [f for f in yesil.getFeatures() if f['sinif_kod'] == 1]
# iç içe/çakışan park poligonlarını (örn. park içindeki oyun alanı) tek parka birleştir
birlesik = QgsGeometry.unaryUnion([QgsGeometry(f.geometry()) for f in park_ham])
parcalar = [QgsGeometry.fromPolygonXY(p) for p in birlesik.asMultiPolygon()] if birlesik.isMultipart() \
    else [birlesik]
parklar = bellek_katmani('parklar', 'MultiPolygon',
                         [alan('park_id', 'i'), alan('ad', 's'), alan('alan_m2', 'd'), alan('alan_ha', 'd'),
                          alan('who_05ha', 's'), alan('mahalle', 's'), alan('calisma_ici', 's'),
                          alan('osm_idler', 's')])
feats = []
for i, pg in enumerate(sorted(parcalar, key=lambda x: -x.area()), start=1):
    # parçanın içindeki orijinal poligonlardan isim al (en büyük isimli olan)
    isimler = sorted([(f.geometry().area(), deger(f, 'ad'), deger(f, 'osm_id')) for f in park_ham
                      if pg.intersects(f.geometry().pointOnSurface())], key=lambda t: -t[0])
    ad = next((n for a, n, o in isimler if n), None) or 'İsimsiz park'
    osm_ids = ';'.join(o for a, n, o in isimler if o)
    ha = pg.area() / 1e4
    g = QgsGeometry(pg); g.convertToMultiType()
    nf = QgsFeature(parklar.fields()); nf.setGeometry(g)
    nf.setAttributes([i, ad, round(pg.area(), 1), round(ha, 3), 'Evet' if ha >= WHO_MIN_HA else 'Hayır',
                      mahalle_bul(pg) or 'Çalışma alanı dışı',
                      'Evet' if CALISMA_ALANI.intersects(pg) else 'Hayır', osm_ids])
    feats.append(nf)
parklar.dataProvider().addFeatures(feats); parklar.updateExtents()
PARK_GEOM = {f.id(): QgsGeometry(f.geometry()) for f in parklar.getFeatures()}
PARK_AD = {f.id(): f['ad'] for f in parklar.getFeatures()}
PARK_IDX = QgsSpatialIndex(parklar.getFeatures())
BUYUK = {fid: g for fid, g in PARK_GEOM.items() if g.area() >= WHO_MIN_HA * 1e4}
BUYUK_IDX = QgsSpatialIndex()
for f in parklar.getFeatures():
    if f.id() in BUYUK:
        BUYUK_IDX.addFeature(f)
log('   %d kamusal park (%d tanesi ≥0,5 ha)' % (parklar.featureCount(), len(BUYUK)))

# ============================================================================ 4) BUFFER (TAMPON)
log('4/7 300 m ve 500 m tampon bölgeler oluşturuluyor...')
tampon = {}
for m in (300, 500):
    t = processing.run('native:buffer', {'INPUT': parklar, 'DISTANCE': m, 'SEGMENTS': 16,
                                          'END_CAP_STYLE': 0, 'JOIN_STYLE': 0, 'MITER_LIMIT': 2,
                                          'DISSOLVE': True, 'OUTPUT': 'memory:'}, feedback=fb)['OUTPUT']
    tl = bellek_katmani('park_tampon_%d' % m, 'MultiPolygon', [alan('mesafe_m', 'i'), alan('kapsama_ha', 'd')])
    tg = QgsGeometry.unaryUnion([f.geometry() for f in t.getFeatures()])
    ic = tg.intersection(CALISMA_ALANI)
    g = QgsGeometry(tg); g.convertToMultiType()
    nf = QgsFeature(tl.fields()); nf.setGeometry(g); nf.setAttributes([m, round(ic.area() / 1e4, 2)])
    tl.dataProvider().addFeatures([nf]); tl.updateExtents()
    tampon[m] = (tl, tg)
    log('   %d m tampon, çalışma alanının %%%.1f’ini kapsıyor' % (m, 100 * ic.area() / CALISMA_ALANI.area()))

# ============================================================================ 5) YOL AĞI + ERİŞİM
log('5/7 Yaya yol ağı ve erişim noktaları hazırlanıyor...')
yol_ham = katman_yukle('yollar.geojson', 'LineString', 'yollar_ham', ['@id', 'name', 'highway', 'foot', 'access'])
yollar = bellek_katmani('yaya_ag', 'MultiLineString', [alan('osm_id', 's'), alan('highway', 's'),
                                                         alan('ad', 's')])
feats = []
for f in yol_ham.getFeatures():
    hw = deger(f, 'highway')
    if hw in YURUNMEZ_YOLLAR or deger(f, 'foot') == 'no' or deger(f, 'access') == 'no':
        continue
    g = QgsGeometry(f.geometry()); g.convertToMultiType()
    nf = QgsFeature(yollar.fields()); nf.setGeometry(g)
    nf.setAttributes([deger(f, '@id') or deger(f, 'id'), hw, deger(f, 'name')])
    feats.append(nf)
yollar.dataProvider().addFeatures(feats); yollar.updateExtents()
log('   %d yürünebilir yol parçası' % yollar.featureCount())

# park erişim noktaları: park sınırı boyunca her 20 m'de bir nokta (+ köşeler)
giris = bellek_katmani('park_erisim_noktalari', 'Point', [alan('park_id', 'i'), alan('ad', 's')])
feats, GIRIS_PARK = [], []
for f in parklar.getFeatures():
    sinir = QgsGeometry(f.geometry()).convertToType(QgsWkbTypes.LineGeometry, True)
    uz = sinir.length()
    n = max(1, int(uz // GIRIS_ARALIK))
    noktalar = [sinir.interpolate(i * uz / n) for i in range(n)]
    for p in noktalar:
        if p.isEmpty():
            continue
        nf = QgsFeature(giris.fields()); nf.setGeometry(p); nf.setAttributes([f['park_id'], f['ad']])
        feats.append(nf); GIRIS_PARK.append(f.id())
giris.dataProvider().addFeatures(feats); giris.updateExtents()

# kökenler: 50 m altıgen grid (yerleşim alanı vekili) + OSM binaları
log('   50 m altıgen grid oluşturuluyor...')
ext = CALISMA_ALANI.boundingBox()
grid_ham = processing.run('native:creategrid', {
    'TYPE': 4, 'EXTENT': '%f,%f,%f,%f [EPSG:5254]' % (ext.xMinimum(), ext.xMaximum(), ext.yMinimum(), ext.yMaximum()),
    'HSPACING': GRID_ARALIK, 'VSPACING': GRID_ARALIK, 'HOVERLAY': 0, 'VOVERLAY': 0, 'CRS': CRS_M,
    'OUTPUT': 'memory:'}, feedback=fb)['OUTPUT']
# yeşil alan (park, saray bahçesi, koru, mezarlık) içinde kalan hücreler yerleşim sayılmaz
yesil_yerlesim_disi = QgsGeometry.unaryUnion([f.geometry() for f in yesil.getFeatures()
                                              if f['sinif_kod'] in (1, 2, 3, 4, 6)])
grid = bellek_katmani('grid_erisim', 'Polygon',
                      [alan('hucre_id', 'i'), alan('mahalle', 's'), alan('d_kus_m', 'd'), alan('d_ag_m', 'd'),
                       alan('d_who_m', 'd'), alan('sinif_kus', 's'), alan('sinif_ag', 's'),
                       alan('kod_kus', 'i'), alan('kod_ag', 'i'), alan('en_yakin_park', 's')])
grid_feats, grid_pts = [], []
hid = 0
for f in grid_ham.getFeatures():
    g = f.geometry()
    c = g.centroid()
    if not CALISMA_ALANI.contains(c) or yesil_yerlesim_disi.contains(c):
        continue
    hid += 1
    nf = QgsFeature(grid.fields()); nf.setGeometry(QgsGeometry(g))
    nf.setAttributes([hid, mahalle_bul(g), None, None, None, None, None, None, None, None])
    grid_feats.append(nf); grid_pts.append(c.asPoint())
log('   %d yerleşim hücresi' % len(grid_feats))

bina_ham = katman_yukle('binalar.geojson', 'Polygon', 'binalar_ham', ['@id', 'building'])
bina = bellek_katmani('binalar_erisim', 'MultiPolygon',
                      [alan('osm_id', 's'), alan('bina_tipi', 's'), alan('mahalle', 's'), alan('d_kus_m', 'd'),
                       alan('d_ag_m', 'd'), alan('sinif_kus', 's'), alan('sinif_ag', 's'), alan('kod_kus', 'i'),
                       alan('kod_ag', 'i'), alan('en_yakin_park', 's')])
bina_feats, bina_pts = [], []
for f in bina_ham.getFeatures():
    g = QgsGeometry(f.geometry())
    c = g.pointOnSurface()
    if not CALISMA_ALANI.contains(c):
        continue
    g.convertToMultiType()
    nf = QgsFeature(bina.fields()); nf.setGeometry(g)
    nf.setAttributes([deger(f, '@id') or deger(f, 'id'), deger(f, 'building'), mahalle_bul(g),
                      None, None, None, None, None, None, None])
    bina_feats.append(nf); bina_pts.append(c.asPoint())
log('   Çalışma alanında %d OSM binası' % len(bina_feats))

# ---- 5a) kuş uçuşu mesafe
for feats_, pts_ in ((grid_feats, grid_pts), (bina_feats, bina_pts)):
    for nf, p in zip(feats_, pts_):
        pg = QgsGeometry.fromPointXY(p)
        d, pid = en_yakin_mesafe(pg, PARK_IDX, PARK_GEOM)
        nf['d_kus_m'] = round(d, 1); nf['sinif_kus'] = sinif(d); nf['kod_kus'] = sinif_kodu(d)
        nf['en_yakin_park'] = PARK_AD.get(pid)
        if 'd_who_m' in [x.name() for x in nf.fields()]:
            dw, _ = en_yakin_mesafe(pg, BUYUK_IDX, BUYUK)
            nf['d_who_m'] = round(dw, 1)

# ---- 5b) yol ağı üzerinden yürüme mesafesi (çok kaynaklı Dijkstra)
log('   Yol ağı grafı kuruluyor (Dijkstra)...')
giris_pts = [f.geometry().asPoint() for f in giris.getFeatures()]
tum_noktalar = giris_pts + grid_pts + bina_pts
director = QgsVectorLayerDirector(yollar, -1, '', '', '', QgsVectorLayerDirector.DirectionBoth)
director.addStrategy(QgsNetworkDistanceStrategy())
builder = QgsGraphBuilder(CRS_M, True, 0.5)
baglanan = director.makeGraph(builder, tum_noktalar, fb)
graf = builder.graph()
# sanal kaynak düğüm: tüm park erişim noktalarına 0 maliyetle bağlı → tek Dijkstra ile en yakın park
kaynak = graf.addVertex(QgsPointXY(0, 0))
for i, p in enumerate(giris_pts):
    v = graf.findVertex(baglanan[i])
    if v >= 0:
        # erişim noktasından yola yaklaşma mesafesi de maliyete eklenir
        graf.addEdge(kaynak, v, [p.distance(baglanan[i])])
agac, maliyet = QgsGraphAnalyzer.dijkstra(graf, kaynak, 0)


def ag_mesafesi(nokta, bagli):
    v = graf.findVertex(bagli)
    if v < 0 or agac[v] == -1:
        return float('inf')
    return maliyet[v] + nokta.distance(bagli)       # + binadan/hücreden yola yaklaşma


ofs = len(giris_pts)
for j, (nf, p) in enumerate(zip(grid_feats, grid_pts)):
    d = ag_mesafesi(p, baglanan[ofs + j])
    d = 0.0 if nf['d_kus_m'] == 0 else d
    nf['d_ag_m'] = None if d == float('inf') else round(max(d, nf['d_kus_m']), 1)
    nf['sinif_ag'] = sinif(d); nf['kod_ag'] = sinif_kodu(d)
ofs += len(grid_pts)
for j, (nf, p) in enumerate(zip(bina_feats, bina_pts)):
    d = ag_mesafesi(p, baglanan[ofs + j])
    nf['d_ag_m'] = None if d == float('inf') else round(max(d, nf['d_kus_m']), 1)
    nf['sinif_ag'] = sinif(d); nf['kod_ag'] = sinif_kodu(d)
grid.dataProvider().addFeatures(grid_feats); grid.updateExtents()
bina.dataProvider().addFeatures(bina_feats); bina.updateExtents()

# ============================================================================ 6) MAHALLE ÖZETİ
log('6/7 Mahalle bazında yeterlilik hesaplanıyor...')
park_birlesik = QgsGeometry.unaryUnion(list(PARK_GEOM.values()))
yesil_birlesik = QgsGeometry.unaryUnion([f.geometry() for f in yesil.getFeatures()])
ozet = []


def yuzde(liste, kosul):
    return round(100.0 * sum(1 for x in liste if kosul(x)) / len(liste), 1) if liste else None


for ad in CALISMA_MAHALLELERI:
    mg = MAH_GEOM[ad]
    nuf = NUFUS_2025[ad]
    park_m2 = park_birlesik.intersection(mg).area()
    yesil_m2 = yesil_birlesik.intersection(mg).area()
    hucre = [f for f in grid_feats if f['mahalle'] == ad]
    bn = [f for f in bina_feats if f['mahalle'] == ad]
    park_say = sum(1 for f in parklar.getFeatures() if f['mahalle'] == ad)
    ozet.append({
        'mahalle': ad, 'alan_ha': round(mg.area() / 1e4, 2), 'nufus_2025': nuf,
        'yogunluk_kisi_ha': round(nuf / (mg.area() / 1e4), 1),
        'park_sayisi': park_say, 'park_alani_m2': round(park_m2), 'park_orani_yuzde': round(100 * park_m2 / mg.area(), 1),
        'kisi_basi_park_m2': round(park_m2 / nuf, 2),
        'standart_10m2_durum': 'Karşılıyor' if park_m2 / nuf >= STANDART_M2_KISI else 'Karşılamıyor',
        'toplam_yesil_m2': round(yesil_m2), 'yesil_orani_yuzde': round(100 * yesil_m2 / mg.area(), 1),
        'kisi_basi_yesil_m2': round(yesil_m2 / nuf, 2),
        'hucre_sayisi': len(hucre),
        'kus_300_yuzde': yuzde(hucre, lambda f: f['kod_kus'] == 1),
        'kus_500_yuzde': yuzde(hucre, lambda f: f['kod_kus'] in (1, 2)),
        'ag_300_yuzde': yuzde(hucre, lambda f: f['kod_ag'] == 1),
        'ag_500_yuzde': yuzde(hucre, lambda f: f['kod_ag'] in (1, 2)),
        'who_300_05ha_yuzde': yuzde(hucre, lambda f: f['d_who_m'] is not None and f['d_who_m'] <= ESIK_1),
        'ort_ag_mesafe_m': round(sum(f['d_ag_m'] for f in hucre if f['d_ag_m'] is not None) /
                                 max(1, sum(1 for f in hucre if f['d_ag_m'] is not None))),
        'osm_bina_sayisi': len(bn), 'osm_bina_yogunlugu_ha': round(len(bn) / (mg.area() / 1e4), 1),
        'bina_ag_300_yuzde': yuzde(bn, lambda f: f['kod_ag'] == 1),
        'bina_ag_500_yuzde': yuzde(bn, lambda f: f['kod_ag'] in (1, 2)),
    })
# toplam satırı
tum_h = grid_feats
nuf_t = sum(NUFUS_2025.values()); alan_t = CALISMA_ALANI.area()
park_t = park_birlesik.intersection(CALISMA_ALANI).area(); yesil_t = yesil_birlesik.intersection(CALISMA_ALANI).area()
ozet.append({
    'mahalle': 'TOPLAM (çalışma alanı)', 'alan_ha': round(alan_t / 1e4, 2), 'nufus_2025': nuf_t,
    'yogunluk_kisi_ha': round(nuf_t / (alan_t / 1e4), 1),
    'park_sayisi': sum(1 for f in parklar.getFeatures() if f['calisma_ici'] == 'Evet'),
    'park_alani_m2': round(park_t), 'park_orani_yuzde': round(100 * park_t / alan_t, 1),
    'kisi_basi_park_m2': round(park_t / nuf_t, 2),
    'standart_10m2_durum': 'Karşılıyor' if park_t / nuf_t >= STANDART_M2_KISI else 'Karşılamıyor',
    'toplam_yesil_m2': round(yesil_t), 'yesil_orani_yuzde': round(100 * yesil_t / alan_t, 1),
    'kisi_basi_yesil_m2': round(yesil_t / nuf_t, 2), 'hucre_sayisi': len(tum_h),
    'kus_300_yuzde': yuzde(tum_h, lambda f: f['kod_kus'] == 1),
    'kus_500_yuzde': yuzde(tum_h, lambda f: f['kod_kus'] in (1, 2)),
    'ag_300_yuzde': yuzde(tum_h, lambda f: f['kod_ag'] == 1),
    'ag_500_yuzde': yuzde(tum_h, lambda f: f['kod_ag'] in (1, 2)),
    'who_300_05ha_yuzde': yuzde(tum_h, lambda f: f['d_who_m'] is not None and f['d_who_m'] <= ESIK_1),
    'ort_ag_mesafe_m': round(sum(f['d_ag_m'] for f in tum_h if f['d_ag_m'] is not None) /
                             max(1, sum(1 for f in tum_h if f['d_ag_m'] is not None))),
    'osm_bina_sayisi': len(bina_feats), 'osm_bina_yogunlugu_ha': round(len(bina_feats) / (alan_t / 1e4), 1),
    'bina_ag_300_yuzde': yuzde(bina_feats, lambda f: f['kod_ag'] == 1),
    'bina_ag_500_yuzde': yuzde(bina_feats, lambda f: f['kod_ag'] in (1, 2)),
})
with open(os.path.join(OUT, 'mahalle_ozet.csv'), 'w', newline='', encoding='utf-8-sig') as fh:
    w = csv.DictWriter(fh, fieldnames=list(ozet[0].keys()), delimiter=';')
    w.writeheader(); w.writerows(ozet)
with open(os.path.join(OUT, 'parklar.csv'), 'w', newline='', encoding='utf-8-sig') as fh:
    w = csv.writer(fh, delimiter=';')
    w.writerow(['park_id', 'ad', 'alan_m2', 'alan_ha', 'who_05ha', 'mahalle', 'calisma_ici', 'osm_idler'])
    for f in parklar.getFeatures():
        w.writerow([f[a] for a in ('park_id', 'ad', 'alan_m2', 'alan_ha', 'who_05ha', 'mahalle', 'calisma_ici', 'osm_idler')])
# mahalle katmanına özet alanlarını ekle
mah.startEditing()
for k in ozet[0].keys():
    if k not in ('mahalle', 'alan_ha', 'nufus_2025'):
        mah.addAttribute(QgsField(k, QVariant.String if k == 'standart_10m2_durum' else QVariant.Double))
mah.updateFields()
satir = {o['mahalle']: o for o in ozet}
for f in mah.getFeatures():
    for k, v in satir[f['mahalle']].items():
        if k not in ('mahalle', 'alan_ha', 'nufus_2025'):
            f[k] = v
    mah.updateFeature(f)
mah.commitChanges()

# ============================================================================ 7) DIŞA AKTARMA
log('7/7 Sonuçlar kaydediliyor...')
# (yeniden çalıştırmada) eski GPKG katmanlarını projeden çıkar, dosyayı sil
for l in list(QgsProject.instance().mapLayers().values()):
    if GPKG.replace('\\', '/').lower() in l.source().replace('\\', '/').lower():
        QgsProject.instance().removeMapLayer(l.id())
if os.path.exists(GPKG):
    os.remove(GPKG)
for lyr in (cal, mah, yesil, parklar, tampon[300][0], tampon[500][0], yollar, giris, grid, bina):
    gpkg_yaz(lyr, lyr.name())

# Web için: çalışma alanı + 600 m çevresine kırp (dosya boyutu küçülsün)
web_kutu = CALISMA_ALANI.buffer(600, 8)


def kirpilmis(lyr, ad):
    out = bellek_katmani(ad, QgsWkbTypes.displayString(lyr.wkbType()), lyr.fields().toList())
    fs = []
    for f in lyr.getFeatures():
        if f.geometry().intersects(web_kutu):
            nf = QgsFeature(out.fields()); nf.setGeometry(f.geometry()); nf.setAttributes(f.attributes()); fs.append(nf)
    out.dataProvider().addFeatures(fs); out.updateExtents()
    return out


web_yaz(mah, 'mahalleler', 'MAHALLELER')
web_yaz(kirpilmis(yesil, 'y'), 'yesil_alanlar', 'YESIL_ALANLAR', alanlar=['ad', 'osm_etiket', 'sinif', 'sinif_kod', 'alan_m2', 'mahalle', 'not'])
web_yaz(kirpilmis(parklar, 'p'), 'parklar', 'PARKLAR')
web_yaz(tampon[300][0], 'tampon_300', 'TAMPON_300', hassasiyet=5)
web_yaz(tampon[500][0], 'tampon_500', 'TAMPON_500', hassasiyet=5)
web_yaz(grid, 'grid_erisim', 'GRID_ERISIM', hassasiyet=6)
web_yaz(bina, 'binalar', 'BINALAR', alanlar=['bina_tipi', 'mahalle', 'd_kus_m', 'd_ag_m', 'kod_kus', 'kod_ag', 'en_yakin_park'])
web_yaz(kirpilmis(yollar, 'r'), 'yollar', 'YOLLAR', alanlar=['highway', 'ad'])
with open(os.path.join(WEB, 'ozet.js'), 'w', encoding='utf-8') as fh:
    fh.write('var OZET = ' + json.dumps(ozet, ensure_ascii=False, indent=1) + ';\n')

# ============================================================================ 8) QGIS PROJESİ + HARİTALAR
from qgis.core import (QgsRasterLayer, QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsFillSymbol,
                       QgsLineSymbol, QgsMarkerSymbol, QgsPalLayerSettings, QgsTextFormat,
                       QgsVectorLayerSimpleLabeling, QgsTextBufferSettings, QgsPrintLayout, QgsLayoutItemMap,
                       QgsLayoutItemLegend, QgsLayoutItemScaleBar, QgsLayoutItemLabel, QgsLayoutItemPicture,
                       QgsLayoutPoint, QgsLayoutSize, QgsUnitTypes, QgsLayoutExporter, QgsRectangle,
                       QgsLegendStyle, QgsLayerTree, QgsApplication, QgsSingleSymbolRenderer)
from qgis.PyQt.QtGui import QColor, QFont

try:
    from qgis.utils import iface
except Exception:
    iface = None
ARAYUZ = iface is not None
BASEMAP = ARAYUZ or os.environ.get('GA_BASEMAP') == '1'
PROJE = QgsProject.instance()
for l in list(PROJE.mapLayers().values()):          # yeniden çalıştırmada temiz başla
    if 'GreenAccess' in l.name() or GPKG.replace('\\', '/').lower() in l.source().replace('\\', '/').lower() \
            or l.name() == 'OpenStreetMap':
        PROJE.removeMapLayer(l.id())
PROJE.setCrs(CRS_M)

# renk körlüğüne uygun sıralı (açıktan koyuya) palet: YlOrRd
RENK_ERISIM = {1: ('Yüksek erişim (≤300 m)', '#fecc5c'), 2: ('Orta erişim (300–500 m)', '#fd8d3c'),
               3: ('Düşük erişim (>500 m)', '#bd0026'), 4: ('Erişim yok', '#7f7f7f')}
if not any(f['kod_ag'] == 4 or f['kod_kus'] == 4 for f in grid_feats + bina_feats):
    RENK_ERISIM.pop(4)
RENK_YESIL = {1: ('Kamusal park / oyun alanı', '#2e7d32'), 2: ('Saray/kasır bahçesi (kısıtlı)', '#9575cd'),
              3: ('Bahçe (erişimi belirsiz)', '#aed581'), 4: ('Koru / ağaçlık alan', '#558b2f'),
              5: ('Çim / diğer yeşil örtü', '#c5e1a5'), 6: ('Mezarlık', '#a1887f')}


def gpkg_katman(ad, gorunen):
    l = QgsVectorLayer(GPKG + '|layername=' + ad, gorunen, 'ogr')
    PROJE.addMapLayer(l, False)
    return l


def kategorik(l, alan_adi, renkler, opak=1.0, cizgi='#555555', cizgi_kal=0.1, nokta=False):
    kats = []
    for kod, (etiket, renk) in renkler.items():
        if nokta:
            sym = QgsMarkerSymbol.createSimple({'color': renk, 'size': '1.6', 'outline_style': 'no'})
        else:
            sym = QgsFillSymbol.createSimple({'color': renk, 'outline_color': cizgi, 'outline_width': str(cizgi_kal)})
        sym.setOpacity(opak)
        kats.append(QgsRendererCategory(kod, sym, etiket))
    l.setRenderer(QgsCategorizedSymbolRenderer(alan_adi, kats))


def etiket(l, ifade, boyut=8, kalin=True, oncelik=5, hepsi=False):
    s = QgsPalLayerSettings()
    s.fieldName = ifade; s.isExpression = True
    s.priority = oncelik
    s.displayAll = hepsi
    tf = QgsTextFormat(); f = QFont('Arial'); f.setBold(kalin); tf.setFont(f); tf.setSize(boyut)
    b = QgsTextBufferSettings(); b.setEnabled(True); b.setSize(0.8); b.setColor(QColor('white')); tf.setBuffer(b)
    s.setFormat(tf)
    l.setLabeling(QgsVectorLayerSimpleLabeling(s)); l.setLabelsEnabled(True)


# katmanları yükle + stil
K = {}
K['alan'] = gpkg_katman('calisma_alani', 'Çalışma alanı')
K['alan'].setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {'style': 'no', 'outline_color': '#111111', 'outline_width': '0.9'})))
K['mah'] = gpkg_katman('calisma_mahalleleri', 'Mahalleler (çalışma alanı)')
K['mah'].setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {'style': 'no', 'outline_color': '#333333', 'outline_width': '0.5', 'outline_style': 'dash'})))
etiket(K['mah'], "replace(\"mahalle\", ' Mahallesi', '')", 10, oncelik=10, hepsi=True)
K['yesil'] = gpkg_katman('yesil_alanlar', 'Yeşil alan sınıfları')
kategorik(K['yesil'], 'sinif_kod', RENK_YESIL, 0.85, '#2f4f2f', 0.05)
K['park'] = gpkg_katman('parklar', 'Kamusal parklar')
K['park'].setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {'color': '#2e7d32', 'outline_color': '#1b4d1e', 'outline_width': '0.3'})))
etiket(K['park'], "if(\"alan_ha\" >= 0.5 and \"ad\" <> 'İsimsiz park', \"ad\", '')", 7, oncelik=8, hepsi=True)
K['t300'] = gpkg_katman('park_tampon_300', '300 m tampon')
K['t300'].setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {'color': '46,125,50,40', 'outline_color': '#1b5e20', 'outline_width': '0.5', 'outline_style': 'dash'})))
K['t500'] = gpkg_katman('park_tampon_500', '500 m tampon')
K['t500'].setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {'color': '255,193,7,30', 'outline_color': '#e65100', 'outline_width': '0.5', 'outline_style': 'dash'})))
K['yol'] = gpkg_katman('yaya_ag', 'Yaya yol ağı (OSM)')
K['yol'].setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({'color': '#9e9e9e', 'width': '0.15'})))
K['giris'] = gpkg_katman('park_erisim_noktalari', 'Park erişim noktaları')
K['giris'].setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
    {'color': '#1b5e20', 'size': '0.8', 'outline_style': 'no'})))
K['grid'] = gpkg_katman('grid_erisim', 'Erişilebilirlik – yol ağı (50 m grid)')
kategorik(K['grid'], 'kod_ag', RENK_ERISIM, 0.7, '#ffffff', 0.05)
K['gridk'] = gpkg_katman('grid_erisim', 'Erişilebilirlik – kuş uçuşu (50 m grid)')
kategorik(K['gridk'], 'kod_kus', RENK_ERISIM, 0.7, '#ffffff', 0.05)
K['bina'] = gpkg_katman('binalar_erisim', 'OSM binaları – yol ağı erişimi')
kategorik(K['bina'], 'kod_ag', RENK_ERISIM, 1.0, '#333333', 0.1)
if BASEMAP:
    K['osm'] = QgsRasterLayer('type=xyz&url=https://tile.openstreetmap.org/{z}/{x}/{y}.png&zmax=19&zmin=0',
                              'OpenStreetMap', 'wms')
    if K['osm'].isValid():
        K['osm'].setOpacity(0.55)
        PROJE.addMapLayer(K['osm'], False)
    else:
        K.pop('osm')

kok = PROJE.layerTreeRoot()
grup = kok.insertGroup(0, 'GreenAccess sonuçlar')
for k in ('alan', 'mah', 'park', 't300', 't500', 'giris', 'bina', 'grid', 'gridk', 'yesil', 'yol', 'osm'):
    if k in K:
        grup.addLayer(K[k])
for k in ('giris', 'gridk', 't500'):
    grup.findLayer(K[k].id()).setItemVisibilityChecked(False)

HARITA_DIR = os.path.join(OUT, 'haritalar')
os.makedirs(HARITA_DIR, exist_ok=True)
KAPSAM = CALISMA_ALANI.boundingBox().buffered(150)
KAYNAK = ('Veri: © OpenStreetMap katkıcıları (ODbL), Overpass API, 11.12.2026; nüfus: TÜİK ADNKS 2025. '
          'Projeksiyon: TUREF / TM30 (EPSG:5254). Analiz: QGIS.')


def harita_ciktisi(dosya, baslik, alt_baslik, katman_anahtarlari, lejant_anahtarlari):
    layout = QgsPrintLayout(PROJE); layout.initializeDefaults(); layout.setName(baslik)
    sayfa = layout.pageCollection().page(0)
    sayfa.setPageSize('A4', sayfa.Landscape)
    katmanlar = [K[k] for k in katman_anahtarlari if k in K]
    if 'osm' in K:
        katmanlar.append(K['osm'])
    harita = QgsLayoutItemMap(layout)
    harita.attemptMove(QgsLayoutPoint(8, 22, QgsUnitTypes.LayoutMillimeters))
    harita.attemptResize(QgsLayoutSize(200, 180, QgsUnitTypes.LayoutMillimeters))
    harita.setLayers(katmanlar); harita.setKeepLayerSet(True)
    harita.setCrs(CRS_M)
    oran = 200.0 / 180.0
    e = QgsRectangle(KAPSAM)
    c = e.center()
    if e.width() / e.height() < oran:
        w = e.height() * oran
        e = QgsRectangle(c.x() - w / 2, e.yMinimum(), c.x() + w / 2, e.yMaximum())
    else:
        h = e.width() / oran
        e = QgsRectangle(e.xMinimum(), c.y() - h / 2, e.xMaximum(), c.y() + h / 2)
    harita.setExtent(e)
    harita.setFrameEnabled(True)
    layout.addLayoutItem(harita)
    bas = QgsLayoutItemLabel(layout); bas.setText(baslik)
    f = QFont('Arial', 16); f.setBold(True); bas.setFont(f)
    bas.attemptMove(QgsLayoutPoint(8, 6, QgsUnitTypes.LayoutMillimeters))
    bas.attemptResize(QgsLayoutSize(280, 9, QgsUnitTypes.LayoutMillimeters)); layout.addLayoutItem(bas)
    alt = QgsLayoutItemLabel(layout); alt.setText(alt_baslik); alt.setFont(QFont('Arial', 10))
    alt.attemptMove(QgsLayoutPoint(8, 14, QgsUnitTypes.LayoutMillimeters))
    alt.attemptResize(QgsLayoutSize(280, 6, QgsUnitTypes.LayoutMillimeters)); layout.addLayoutItem(alt)
    lej = QgsLayoutItemLegend(layout); lej.setLinkedMap(harita); lej.setAutoUpdateModel(False)
    lej.setTitle('Lejant')
    kokm = lej.model().rootGroup(); kokm.removeAllChildren()
    for k in lejant_anahtarlari:
        if k in K:
            kokm.addLayer(K[k])
    lej.attemptMove(QgsLayoutPoint(212, 22, QgsUnitTypes.LayoutMillimeters))
    lej.setStyleFont(QgsLegendStyle.Title, QFont('Arial', 11, QFont.Bold))
    lej.setStyleFont(QgsLegendStyle.Subgroup, QFont('Arial', 9, QFont.Bold))
    lej.setStyleFont(QgsLegendStyle.SymbolLabel, QFont('Arial', 8))
    layout.addLayoutItem(lej)
    ol = QgsLayoutItemScaleBar(layout); ol.setLinkedMap(harita); ol.setStyle('Single Box')
    ol.setUnits(QgsUnitTypes.DistanceMeters); ol.setUnitLabel('m'); ol.setNumberOfSegments(2)
    ol.setNumberOfSegmentsLeft(0); ol.setUnitsPerSegment(200); ol.setHeight(2.5)
    tf = QgsTextFormat(); tf.setFont(QFont('Arial')); tf.setSize(8); ol.setTextFormat(tf)
    ol.attemptMove(QgsLayoutPoint(212, 168, QgsUnitTypes.LayoutMillimeters)); layout.addLayoutItem(ol)
    ok = QgsLayoutItemPicture(layout)
    svg = os.path.join(QgsApplication.svgPaths()[0], 'arrows', 'NorthArrow_02.svg') if QgsApplication.svgPaths() else ''
    if svg and os.path.exists(svg):
        ok.setPicturePath(svg)
        ok.attemptMove(QgsLayoutPoint(270, 150, QgsUnitTypes.LayoutMillimeters))
        ok.attemptResize(QgsLayoutSize(14, 18, QgsUnitTypes.LayoutMillimeters)); layout.addLayoutItem(ok)
    kay = QgsLayoutItemLabel(layout); kay.setText(KAYNAK); kay.setFont(QFont('Arial', 7))
    kay.attemptMove(QgsLayoutPoint(212, 180, QgsUnitTypes.LayoutMillimeters))
    kay.attemptResize(QgsLayoutSize(80, 22, QgsUnitTypes.LayoutMillimeters)); layout.addLayoutItem(kay)
    PROJE.layoutManager().addLayout(layout)
    ayar = QgsLayoutExporter.ImageExportSettings(); ayar.dpi = 200
    QgsLayoutExporter(layout).exportToImage(os.path.join(HARITA_DIR, dosya), ayar)


for lay in list(PROJE.layoutManager().layouts()):
    if lay.name().startswith('Harita'):
        PROJE.layoutManager().removeLayout(lay)
harita_ciktisi('harita1_yesil_alanlar.png', 'Harita 1 – Yeşil alanların sınıflandırılması',
               'Abbasağa ve sınır komşusu mahalleler (Beşiktaş) – OSM etiketlerine göre yeşil alan türleri',
               ['alan', 'mah', 'yesil', 'yol'], ['yesil', 'mah'])
harita_ciktisi('harita2_tampon.png', 'Harita 2 – Kamusal parklara 300 m ve 500 m tampon bölgeler',
               'Kuş uçuşu mesafe (buffer) analizi', ['alan', 'mah', 'park', 't300', 't500', 'yol'],
               ['park', 't300', 't500', 'mah'])
harita_ciktisi('harita3_erisim_kusucusu.png', 'Harita 3 – Kuş uçuşu mesafeye göre park erişimi',
               '50 m altıgen yerleşim hücreleri – en yakın kamusal parka kuş uçuşu mesafe', ['alan', 'mah', 'park', 'gridk'],
               ['gridk', 'park', 'mah'])
harita_ciktisi('harita4_erisim_yolagi.png', 'Harita 4 – Yol ağı üzerinden yürüme mesafesine göre park erişimi',
               '50 m altıgen yerleşim hücreleri – en yakın kamusal parka yaya ağı mesafesi (Dijkstra)',
               ['alan', 'mah', 'park', 'grid', 'yol'], ['grid', 'park', 'yol', 'mah'])
harita_ciktisi('harita5_binalar.png', 'Harita 5 – OSM binalarının park erişimi (yol ağı)',
               'Not: OSM bina verisi Abbasağa ve Cihannüma’da belirgin biçimde eksiktir',
               ['alan', 'mah', 'park', 'bina', 'yol'], ['bina', 'park', 'mah'])
PROJE.write(os.path.join(BASE, 'GreenAccess.qgz'))
if ARAYUZ:
    iface.mapCanvas().setDestinationCrs(CRS_M)
    iface.mapCanvas().setExtent(KAPSAM); iface.mapCanvas().refresh()

log('TAMAMLANDI → ' + OUT)
for o in ozet:
    log('   %-24s park/kişi=%6.2f m²  ağ≤300m=%5s%%  ağ≤500m=%5s%%' %
        (o['mahalle'], o['kisi_basi_park_m2'], o['ag_300_yuzde'], o['ag_500_yuzde']))
