/* GreenAccess – iki dilli Leaflet web haritası (veriler: QGIS analiz betiği → data/*.js) */
(function () {
  'use strict';
  var dil = document.documentElement.lang === 'en' ? 'en' : 'tr';
  var t = function (tr, en) { return dil === 'en' ? en : tr; };
  var ERISIM = {
    1: { tr: 'Yüksek erişim (≤300 m)', en: 'High access (≤300 m)', kisa: '≤300 m', renk: '#fecc5c' },
    2: { tr: 'Orta erişim (300–500 m)', en: 'Medium access (300–500 m)', kisa: '300–500 m', renk: '#fd8d3c' },
    3: { tr: 'Düşük erişim (>500 m)', en: 'Low access (>500 m)', kisa: '>500 m', renk: '#bd0026' }
  };
  var YESIL = {
    1: { tr: 'Kamusal park / oyun alanı', en: 'Public park / playground', renk: '#2e7d32' },
    2: { tr: 'Saray/kasır bahçesi (kısıtlı erişim)', en: 'Palace garden (restricted access)', renk: '#9575cd' },
    3: { tr: 'Bahçe (erişimi belirsiz)', en: 'Garden (access unknown)', renk: '#aed581' },
    4: { tr: 'Koru / ağaçlık alan', en: 'Woodland', renk: '#558b2f' },
    5: { tr: 'Çim / diğer yeşil örtü', en: 'Grass / other green cover', renk: '#c5e1a5' },
    6: { tr: 'Mezarlık', en: 'Cemetery', renk: '#a1887f' }
  };
  var STANDART = 10, olcut = 'ag', secili = 'TOPLAM';
  var fmt = function (v, b) { return (v === null || v === undefined || isNaN(v)) ? '–' :
    Number(v).toLocaleString(dil === 'en' ? 'en-GB' : 'tr-TR', { minimumFractionDigits: b || 0, maximumFractionDigits: b || 0 }); };
  var kisa = function (m) { return (m || '–').replace(' Mahallesi', ''); };
  var parkAdi = function (a) { return a === 'İsimsiz park' ? t('İsimsiz park', 'Unnamed park') : (a || '–'); };
  var evet = function (v) { return v === 'Evet' ? t('Evet', 'Yes') : (v === 'Hayır' ? t('Hayır', 'No') : v); };
  var esc = function (s) { return String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var TOPLAM = OZET[OZET.length - 1].mahalle;
  var ozet = function (m) { return OZET.filter(function (o) { return o.mahalle === m; })[0]; };
  var MAH = OZET.filter(function (o) { return o.mahalle.indexOf('TOPLAM') !== 0; }).map(function (o) { return o.mahalle; });

  // ---------------------------------------------------------------- harita
  var harita = L.map('harita', { preferCanvas: true, minZoom: 12, maxZoom: 19 });
  var osm = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19,
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' });
  var gri = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 19, maxNativeZoom: 16, attribution: '© Esri, HERE, Garmin, © OpenStreetMap' });
  var uydu = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 19, attribution: '© Esri, Maxar, Earthstar Geographics' });
  osm.addTo(harita);
  L.control.scale({ metric: true, imperial: false, position: 'bottomleft' }).addTo(harita);
  [['tampon', 380], ['grid', 390], ['yesil', 400], ['yol', 410], ['bina', 420], ['park', 430], ['mahalle', 440]]
    .forEach(function (p) { harita.createPane(p[0]).style.zIndex = p[1]; });
  var tablo = function (s) { return '<table>' + s.map(function (r) { return '<tr><td>' + r[0] + '</td><td>' + esc(r[1]) + '</td></tr>'; }).join('') + '</table>'; };

  var tampon500 = L.geoJSON(TAMPON_500, { pane: 'tampon', interactive: false,
    style: { color: '#e65100', weight: 2, dashArray: '6 5', fillColor: '#ffb74d', fillOpacity: 0.10 } });
  var tampon300 = L.geoJSON(TAMPON_300, { pane: 'tampon', interactive: false,
    style: { color: '#1b5e20', weight: 2, dashArray: '6 5', fillColor: '#66bb6a', fillOpacity: 0.12 } });

  var kod = function (p) { return olcut === 'ag' ? p.kod_ag : p.kod_kus; };
  var gridStil = function (f) { var e = ERISIM[kod(f.properties)]; return { fillColor: e ? e.renk : '#9e9e9e', fillOpacity: 0.62, color: '#fff', weight: 0.4 }; };
  var grid = L.geoJSON(GRID_ERISIM, { pane: 'grid', style: gridStil, onEachFeature: function (f, l) {
    l.bindPopup(function () { var p = f.properties, e = ERISIM[kod(p)];
      return '<h3>' + t('Yerleşim hücresi', 'Residential cell') + ' #' + p.hucre_id + '</h3>' + tablo([
        [t('Mahalle', 'Quarter'), kisa(p.mahalle)], [t('En yakın park', 'Nearest park'), parkAdi(p.en_yakin_park)],
        [t('Kuş uçuşu', 'Straight line'), fmt(p.d_kus_m) + ' m'], [t('Yürüme (yol ağı)', 'Walking (network)'), fmt(p.d_ag_m) + ' m'],
        [t('≥0,5 ha parka (WHO)', 'To ≥0.5 ha park (WHO)'), fmt(p.d_who_m) + ' m'], [t('Erişim sınıfı', 'Access class'), e ? e.kisa : '–']]); });
  } });

  var yesil = L.geoJSON(YESIL_ALANLAR, { pane: 'yesil',
    style: function (f) { var c = YESIL[f.properties.sinif_kod] || { renk: '#9e9e9e' }; return { fillColor: c.renk, fillOpacity: 0.75, color: '#33691e', weight: 0.4 }; },
    onEachFeature: function (f, l) { l.bindPopup(function () { var p = f.properties, c = YESIL[p.sinif_kod];
      return '<h3>' + esc(p.ad || t('İsimsiz yeşil alan', 'Unnamed green area')) + '</h3>' + tablo([
        [t('Sınıf', 'Class'), c ? c[dil] : p.sinif], [t('OSM etiketi', 'OSM tag'), p.osm_etiket], [t('Alan', 'Area'), fmt(p.alan_m2) + ' m²'],
        [t('Mahalle', 'Quarter'), p.mahalle ? kisa(p.mahalle) : t('Çalışma alanı dışı', 'Outside study area')]]) +
        (p.sinif_kod === 2 ? '<p style="margin:6px 0 0;font-size:12px;color:#55615a">' + t('Milli Saraylar yönetiminde; ücretli/saatli giriş', 'Managed by Milli Saraylar; ticketed/time-limited entry') + '</p>' : ''); }); } });

  var parkStil = { fillColor: '#2e7d32', fillOpacity: 0.9, color: '#1b4d1e', weight: 1 };
  var parklar = L.geoJSON(PARKLAR, { pane: 'park', style: function () { return parkStil; }, onEachFeature: function (f, l) {
    l.bindPopup(function () { var p = f.properties;
      return '<h3>' + esc(parkAdi(p.ad)) + '</h3>' + tablo([[t('Alan', 'Area'), fmt(p.alan_m2) + ' m²'], [t('Alan (ha)', 'Area (ha)'), fmt(p.alan_ha, 2) + ' ha'],
        [t('WHO ölçütü (≥0,5 ha)', 'WHO size (≥0.5 ha)'), evet(p.who_05ha)], [t('Mahalle', 'Quarter'), p.mahalle === 'Çalışma alanı dışı' ? t('Çalışma alanı dışı', 'Outside study area') : kisa(p.mahalle)]]); });
    l.on('mouseover', function () { l.setStyle({ weight: 3, color: '#0d3311' }); });
    l.on('mouseout', function () { l.setStyle(parkStil); });
  } });

  var binaStil = function (f) { var e = ERISIM[kod(f.properties)]; return { fillColor: e ? e.renk : '#9e9e9e', fillOpacity: 0.95, color: '#3e2723', weight: 0.5 }; };
  var binalar = L.geoJSON(BINALAR, { pane: 'bina', style: binaStil, onEachFeature: function (f, l) {
    l.bindPopup(function () { var p = f.properties;
      return '<h3>' + t('OSM binası', 'OSM building') + '</h3>' + tablo([[t('Bina tipi (OSM)', 'Building type (OSM)'), p.bina_tipi || '–'],
        [t('Mahalle', 'Quarter'), kisa(p.mahalle)], [t('En yakın park', 'Nearest park'), parkAdi(p.en_yakin_park)],
        [t('Kuş uçuşu', 'Straight line'), fmt(p.d_kus_m) + ' m'], [t('Yürüme (ağ)', 'Walking (network)'), fmt(p.d_ag_m) + ' m']]); });
  } });

  var yollar = L.geoJSON(YOLLAR, { pane: 'yol', interactive: false, style: function (f) {
    var h = f.properties.highway;
    var ana = ['primary', 'secondary', 'tertiary', 'primary_link', 'secondary_link'].indexOf(h) >= 0;
    var yaya = ['footway', 'pedestrian', 'steps', 'path', 'living_street'].indexOf(h) >= 0;
    return { color: ana ? '#616161' : (yaya ? '#8d6e63' : '#9e9e9e'), weight: ana ? 1.6 : 0.8, dashArray: yaya ? '2 3' : null, opacity: 0.85 };
  } });

  var mahStil = function (f) { var s = secili !== 'TOPLAM' && f.properties.mahalle === secili;
    return { color: '#111', weight: s ? 3.5 : 1.6, dashArray: s ? null : '5 4', fill: true, fillOpacity: 0, opacity: 0.9 }; };
  var mahalleler = L.geoJSON(MAHALLELER, { pane: 'mahalle', style: mahStil, onEachFeature: function (f, l) {
    l.bindTooltip(kisa(f.properties.mahalle), { permanent: true, direction: 'center', className: 'mahalle-etiket' });
    l.on('click', function (e) { L.DomEvent.stopPropagation(e); mahalleSec(f.properties.mahalle); });
  } });
  grid.addTo(harita); parklar.addTo(harita); mahalleler.addTo(harita);

  var katmanKontrol = null;
  function katmanKontrolCiz() {
    if (katmanKontrol) harita.removeControl(katmanKontrol);
    var alt = {}, ust = {};
    alt['OpenStreetMap'] = osm; alt[t('Açık gri altlık (Esri)', 'Light grey (Esri)')] = gri; alt[t('Uydu görüntüsü (Esri)', 'Satellite (Esri)')] = uydu;
    ust[t('Mahalle sınırları', 'Quarter boundaries')] = mahalleler; ust[t('Kamusal parklar', 'Public parks')] = parklar;
    ust[t('Yeşil alan sınıfları (tümü)', 'Green area classes (all)')] = yesil; ust[t('300 m tampon bölge', '300 m buffer')] = tampon300;
    ust[t('500 m tampon bölge', '500 m buffer')] = tampon500; ust[t('Erişilebilirlik (50 m hücre)', 'Accessibility (50 m cells)')] = grid;
    ust[t('OSM binaları (erişim sınıfı)', 'OSM buildings (access class)')] = binalar; ust[t('Yol ağı (OSM)', 'Road network (OSM)')] = yollar;
    katmanKontrol = L.control.layers(alt, ust, { collapsed: window.innerWidth < 860, position: 'topright' }).addTo(harita);
  }

  var lejant = L.control({ position: 'bottomright' });
  lejant.onAdd = function () { var d = L.DomUtil.create('div', 'harita-lejant'); L.DomEvent.disableClickPropagation(d); return d; };
  lejant.addTo(harita);
  function lejantCiz() {
    var h = '<h4>' + t('Parka erişim', 'Access to parks') + ' (' + (olcut === 'ag' ? t('yürüme', 'walking') : t('kuş uçuşu', 'straight line')) + ')</h4>';
    [1, 2, 3].forEach(function (k) { h += '<div class="k"><i style="background:' + ERISIM[k].renk + '"></i>' + ERISIM[k][dil] + '</div>'; });
    h += '<div class="ayir"></div><div class="k"><i style="background:#2e7d32"></i>' + YESIL[1][dil] + '</div>';
    if (harita.hasLayer(yesil)) [2, 3, 4, 5, 6].forEach(function (k) { h += '<div class="k"><i style="background:' + YESIL[k].renk + '"></i>' + YESIL[k][dil] + '</div>'; });
    if (harita.hasLayer(tampon300)) h += '<div class="k"><i style="border:2px dashed #1b5e20;background:rgba(102,187,106,.15)"></i>' + t('300 m tampon', '300 m buffer') + '</div>';
    if (harita.hasLayer(tampon500)) h += '<div class="k"><i style="border:2px dashed #e65100;background:rgba(255,183,77,.15)"></i>' + t('500 m tampon', '500 m buffer') + '</div>';
    lejant.getContainer().innerHTML = h;
  }
  harita.on('overlayadd overlayremove', lejantCiz);

  // ---------------------------------------------------------------- panel
  var sec = document.getElementById('mahalleSec');
  function secenekler() {
    sec.innerHTML = '<option value="TOPLAM">' + t('Tüm çalışma alanı (5 mahalle)', 'Whole study area (5 quarters)') + '</option>' +
      MAH.map(function (m) { return '<option value="' + m + '">' + kisa(m) + '</option>'; }).join('');
    sec.value = secili;
  }
  sec.addEventListener('change', function () { mahalleSec(sec.value); });
  document.querySelectorAll('.anahtar button').forEach(function (b) {
    b.addEventListener('click', function () {
      olcut = b.getAttribute('data-olcut');
      document.querySelectorAll('.anahtar button').forEach(function (x) { x.classList.toggle('secili', x === b); });
      grid.setStyle(gridStil); binalar.setStyle(binaStil); panelCiz();
    });
  });
  function mahalleSec(m) {
    secili = m; sec.value = m; mahalleler.setStyle(mahStil);
    if (m === 'TOPLAM') harita.fitBounds(mahalleler.getBounds(), { padding: [20, 20] });
    else mahalleler.eachLayer(function (l) { if (l.feature.properties.mahalle === m) harita.fitBounds(l.getBounds(), { padding: [40, 40], maxZoom: 17 }); });
    panelCiz();
  }
  function kart(e, d, b, a, g) { return '<div class="kart' + (g ? ' genis' : '') + '"><div class="etiket">' + e + '</div><div class="deger">' + d + (b ? '<small>' + b + '</small>' : '') + '</div>' + (a ? '<div class="alt">' + a + '</div>' : '') + '</div>'; }
  function yildizHaric() { var a = 0, n = 0; MAH.forEach(function (m) { if (m.indexOf('Yıldız') === 0) return; var o = ozet(m); a += o.park_alani_m2; n += o.nufus_2025; }); return a / n; }
  function altinda() { return MAH.filter(function (m) { return ozet(m).kisi_basi_park_m2 < STANDART; }).length; }

  function kartlar() {
    var o = ozet(secili === 'TOPLAM' ? TOPLAM : secili);
    var p3 = olcut === 'ag' ? o.ag_300_yuzde : o.kus_300_yuzde, p5 = olcut === 'ag' ? o.ag_500_yuzde : o.kus_500_yuzde;
    var iyi = o.kisi_basi_park_m2 >= STANDART, oran = Math.min(o.kisi_basi_park_m2 / 20, 1) * 100, olc = olcut === 'ag' ? t('yürüme', 'walking') : t('kuş uçuşu', 'straight line');
    var h = kart(t('Nüfus (TÜİK 2025)', 'Population (TÜİK 2025)'), fmt(o.nufus_2025), t(' kişi', ' people'), fmt(o.alan_ha, 1) + ' ha · ' + fmt(o.yogunluk_kisi_ha) + t(' kişi/ha', ' pers./ha'));
    h += kart(t('Kamusal park', 'Public parks'), fmt(o.park_sayisi), '', fmt(o.park_alani_m2) + ' m² · ' + fmt(o.park_orani_yuzde, 1) + t('% alan', '% of area'));
    h += '<div class="kart genis"><div class="etiket">' + t('Kişi başı kamusal park alanı', 'Public park area per person') + '</div><div class="deger">' + fmt(o.kisi_basi_park_m2, 2) +
      '<small> m²</small> <span class="durum ' + (iyi ? 'iyi' : 'kotu') + '">' + (iyi ? t('✓ Standardı karşılıyor', '✓ Meets standard') : t('✗ Standardın altında', '✗ Below standard')) + '</span></div>' +
      '<div class="ilerleme"><i style="width:' + oran + '%"></i><b style="left:50%"></b></div><div class="alt">' + t('Standart: 10 m²/kişi · tüm yeşil örtü: ', 'Standard: 10 m²/person · all green cover: ') + fmt(o.kisi_basi_yesil_m2, 1) + ' m²</div>' +
      (secili === 'TOPLAM' ? '<div class="alt" style="color:#8e1b12">⚠ ' + t('Ortalamayı Yıldız Parkı (37,9 ha) yükseltiyor: 5 mahalleden ' + altinda() + '’ü standardın altında; Yıldız hariç ' + fmt(yildizHaric(), 2) + ' m²/kişi',
        'Yıldız Parkı (37.9 ha) lifts the average: ' + altinda() + ' of 5 quarters are below the standard; without Yıldız ' + fmt(yildizHaric(), 2) + ' m²/person') + '</div>' : '') + '</div>';
    h += kart(t('≤300 m erişim', '≤300 m access'), fmt(p3, 1) + '%', '', t('yerleşim hücreleri · ', 'residential cells · ') + olc);
    h += kart(t('≤500 m erişim', '≤500 m access'), fmt(p5, 1) + '%', '', t('yerleşim hücreleri · ', 'residential cells · ') + olc);
    h += kart(t('WHO göstergesi', 'WHO indicator'), fmt(o.who_300_05ha_yuzde, 1) + '%', '', t('≥0,5 ha parka ≤300 m (kuş uçuşu)', '≤300 m to a ≥0.5 ha park (straight line)'));
    h += kart(t('Ort. yürüme mesafesi', 'Mean walking distance'), fmt(o.ort_ag_mesafe_m), ' m', t('en yakın kamusal parka', 'to the nearest public park'));
    h += kart(t('OSM bina verisi', 'OSM building data'), fmt(o.osm_bina_sayisi), t(' bina', ' buildings'), fmt(o.osm_bina_yogunlugu_ha, 1) + t(' bina/ha · ', ' bldgs/ha · ') +
      (o.osm_bina_yogunlugu_ha < 5 ? t('⚠ eksik olabilir', '⚠ likely incomplete') : t('görece iyi', 'fairly good')), true);
    document.getElementById('kartlar').innerHTML = h;
  }

  var ip = document.getElementById('ipucu');
  function ipGoster(e, h) { ip.innerHTML = h; ip.hidden = false; ipTasi(e); }
  function ipTasi(e) { ip.style.left = Math.min(e.clientX + 14, window.innerWidth - 270) + 'px'; ip.style.top = (e.clientY + 12) + 'px'; }
  function ipGizle() { ip.hidden = true; }
  function sayim() {
    var s = {}; MAH.concat(['TOPLAM']).forEach(function (m) { s[m] = { 1: 0, 2: 0, 3: 0, n: 0 }; });
    GRID_ERISIM.features.forEach(function (f) { var k = kod(f.properties), m = f.properties.mahalle;
      if (s[m] && s[m][k] !== undefined) { s[m][k]++; s[m].n++; s.TOPLAM[k]++; s.TOPLAM.n++; } });
    return s;
  }
  function erisimGrafigi() {
    document.getElementById('olcutEtiket').textContent = '(' + (olcut === 'ag' ? t('yol ağı', 'network') : t('kuş uçuşu', 'straight line')) + ')';
    document.getElementById('erisimLejant').innerHTML = [1, 2, 3].map(function (k) { return '<span><i style="background:' + ERISIM[k].renk + '"></i>' + ERISIM[k].kisa + '</span>'; }).join('');
    var s = sayim(), kap = document.getElementById('grafikErisim'); kap.innerHTML = '';
    MAH.concat(['TOPLAM']).forEach(function (m) {
      var c = s[m], r = document.createElement('div'); r.className = 'cubuk-satir';
      var ad = m === 'TOPLAM' ? t('Toplam', 'Total') : kisa(m);
      r.innerHTML = '<div class="ad' + (m === secili ? ' secili' : '') + '">' + ad + '</div><div class="yigin"></div><div class="sayi">' + fmt(100 * c[1] / c.n, 0) + '%</div>';
      var y = r.querySelector('.yigin');
      [1, 2, 3].forEach(function (k) { if (!c[k]) return; var d = document.createElement('div'); d.style.flex = String(c[k]); d.style.background = ERISIM[k].renk;
        d.addEventListener('mouseenter', function (e) { ipGoster(e, '<b>' + ad + '</b><br>' + ERISIM[k][dil] + '<br>' + fmt(c[k]) + ' / ' + fmt(c.n) + t(' hücre · ', ' cells · ') + fmt(100 * c[k] / c.n, 1) + '%'); });
        d.addEventListener('mousemove', ipTasi); d.addEventListener('mouseleave', ipGizle); y.appendChild(d); });
      kap.appendChild(r);
    });
  }
  function kisiBasiGrafigi() {
    var M = 20, kap = document.getElementById('grafikKisiBasi');
    kap.innerHTML = MAH.concat([TOPLAM]).map(function (m) {
      var o = ozet(m), v = o.kisi_basi_park_m2, top = m === TOPLAM, ok = v >= STANDART;
      return '<div class="cubuk-satir" data-m="' + m + '"><div class="ad' + ((m === secili || (top && secili === 'TOPLAM')) ? ' secili' : '') + '">' + (top ? t('Toplam', 'Total') : kisa(m)) + '</div>' +
        '<div class="cubuk-alan"><div class="cubuk" style="width:' + (Math.min(v, M) / M * 100) + '%;background:' + (top ? '#6b7f72' : '#2e7d32') + '">' + (v > M ? '<span class="kirik"></span>' : '') + '</div><div class="kesik" style="left:50%"></div></div>' +
        '<div class="sayi">' + fmt(v, 1) + ' <span class="isaret">' + (ok ? '✓' : '✗') + '</span></div></div>';
    }).join('') + '<div class="eksen"><div></div><div>' + [0, 5, 10, 15, 20].map(function (x) { return '<span style="left:' + (x / M * 100) + '%">' + x + (x === 20 ? '+' : '') + '</span>'; }).join('') + '</div><div>m²</div></div>';
    kap.querySelectorAll('.cubuk-satir').forEach(function (r) { var o = ozet(r.getAttribute('data-m'));
      r.addEventListener('mouseenter', function (e) { ipGoster(e, '<b>' + (o.mahalle === TOPLAM ? t('Toplam', 'Total') : kisa(o.mahalle)) + '</b><br>' + t('Park alanı: ', 'Park area: ') + fmt(o.park_alani_m2) + ' m²<br>' +
        t('Nüfus: ', 'Population: ') + fmt(o.nufus_2025) + '<br>' + t('Kişi başı: ', 'Per person: ') + fmt(o.kisi_basi_park_m2, 2) + ' m²'); });
      r.addEventListener('mousemove', ipTasi); r.addEventListener('mouseleave', ipGizle); });
  }
  function panelCiz() { kartlar(); erisimGrafigi(); kisiBasiGrafigi(); lejantCiz(); }

  // ---------------------------------------------------------------- dil
  function dilAyarla(l) {
    dil = l; document.documentElement.lang = l;
    try { localStorage.setItem('ga-lang', l); } catch (e) {}
    document.querySelectorAll('.dil button').forEach(function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-l') === l)); });
    document.getElementById('anaLink').href = 'index.html#' + l;
    document.title = t('GreenAccess – Etkileşimli harita', 'GreenAccess – Interactive map');
    secenekler(); katmanKontrolCiz(); panelCiz(); harita.closePopup();
  }
  document.querySelectorAll('.dil button').forEach(function (b) { b.addEventListener('click', function () { dilAyarla(b.getAttribute('data-l')); }); });

  harita.fitBounds(mahalleler.getBounds(), { padding: [20, 20] });
  dilAyarla(dil);
})();
