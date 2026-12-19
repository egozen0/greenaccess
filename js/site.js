/* GreenAccess – site betiği: dil seçimi, içerik listeleri, grafikler (OZET verisi QGIS'ten) */
{
  const b = (tr, en) => `<span class="tr">${tr}</span><span class="en">${en === undefined ? tr : en}</span>`;
  const $ = (id) => document.getElementById(id);
  const fmt = (v, d = 0) => (v == null || isNaN(v)) ? '–' : Number(v).toLocaleString(document.documentElement.lang === 'en' ? 'en-GB' : 'tr-TR', { minimumFractionDigits: d, maximumFractionDigits: d });
  const kisa = (m) => m.replace(' Mahallesi', '');
  const RENK = { 1: '#fecc5c', 2: '#fd8d3c', 3: '#bd0026' };
  const MAH = OZET.filter((o) => !o.mahalle.startsWith('TOPLAM'));
  const TOP = OZET.find((o) => o.mahalle.startsWith('TOPLAM'));

  /* ---------------- dil ---------------- */
  function dilAyarla(l) {
    document.documentElement.lang = l;
    try { localStorage.setItem('ga-lang', l); } catch (e) {}
    document.querySelectorAll('.dil button').forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.l === l)));
    document.querySelectorAll('a.harita-link').forEach((a) => { a.href = 'harita.html#' + l; });
    document.title = l === 'en' ? 'GreenAccess – Green space accessibility in Beşiktaş' : 'GreenAccess – Beşiktaş yeşil alan erişilebilirliği';
    ciz();
  }
  document.querySelectorAll('.dil button').forEach((x) => x.addEventListener('click', () => dilAyarla(x.dataset.l)));

  /* ---------------- statik listeler ---------------- */
  $('hedefler').innerHTML = [
    ['Yeşil alanları belirlemek', 'Identify green areas', 'OSM etiketlerinden park, oyun alanı, koru, çim ve mezarlıklar', 'Parks, playgrounds, woods, grass and cemeteries from OSM tags'],
    ['Konum ve büyüklük', 'Location and size', 'Her parkın adı ve alanı (m², ha) QGIS’te hesaplandı', 'Name and area (m², ha) of every park computed in QGIS'],
    ['Bina ve yolları incelemek', 'Examine buildings and roads', 'Yerleşim alanları ve yaya yol ağı parklarla birlikte değerlendirildi', 'Built-up areas and the pedestrian network analysed with the parks'],
    ['300 m ve 500 m tampon', '300 m and 500 m buffers', 'Parkların çevresinde kuş uçuşu tampon bölgeler', 'Straight-line buffer zones around parks'],
    ['Yürüme mesafesi', 'Walking distance', 'Yol ağı üzerinde en kısa yol (Dijkstra) ile gerçek erişim', 'Real access via shortest paths on the street network (Dijkstra)'],
    ['Yeterlilik ve web', 'Adequacy and web', 'Kişi başı park alanı + sonuçların Leaflet haritasında sunulması', 'Park area per person + publishing the results on a Leaflet map']
  ].map((h) => `<div class="hedef"><h3>${b(h[0], h[1])}</h3><p>${b(h[2], h[3])}</p></div>`).join('');

  $('adimlar').innerHTML = [
    ['OpenStreetMap', 'OpenStreetMap', 'Mahalle sınırı, park, bina ve yol verisinin açık kaynağı', 'Open source of boundaries, parks, buildings and roads'],
    ['Overpass Turbo', 'Overpass Turbo', 'Dört sorgu, GeoJSON olarak dışa aktarım', 'Four queries exported as GeoJSON'],
    ['QGIS 3.44', 'QGIS 3.44', 'TUREF/TM30 dönüşümü, sınıflama, buffer, grid ve ağ analizi', 'TUREF/TM30 reprojection, classification, buffers, grid and network analysis'],
    ['GeoPackage + CSV', 'GeoPackage + CSV', '10 analiz katmanı, mahalle tablosu, 5 harita', '10 analysis layers, quarter table, 5 maps'],
    ['Leaflet + VS Code', 'Leaflet + VS Code', 'HTML, CSS, JavaScript; Live Server ile test', 'HTML, CSS, JavaScript; tested with Live Server']
  ].map((a, i) => `<div class="adim"><small>${b('Adım ' + (i + 1), 'Step ' + (i + 1))}</small><h3>${a[0]}</h3><p>${b(a[2], a[3])}</p></div>`).join('');

  $('ozellikler').innerHTML = [
    ['Katman kontrolü', 'Layer control', 'mahalleler, parklar, yeşil alan sınıfları, 300/500 m tampon, erişim gridi, binalar, yollar', 'quarters, parks, green classes, 300/500 m buffers, access grid, buildings, roads'],
    ['Mahalle seçimi', 'Quarter selector', 'haritayı mahalleye yaklaştırır, bilgi panelini günceller', 'zooms to the quarter and updates the info panel'],
    ['Mesafe anahtarı', 'Distance switch', 'yürüme (yol ağı) ↔ kuş uçuşu', 'walking (network) ↔ straight line'],
    ['Açılır pencereler', 'Pop-ups', 'park adı ve alanı, hücre mesafeleri, en yakın park', 'park name and area, cell distances, nearest park'],
    ['Bilgi paneli', 'Info panel', 'nüfus, kişi başı park alanı, erişim oranları, veri kalitesi uyarısı', 'population, park area per person, access shares, data-quality warning'],
    ['Altlıklar', 'Base maps', 'OpenStreetMap, Esri açık gri, Esri uydu', 'OpenStreetMap, Esri light grey, Esri imagery']
  ].map((o) => `<li><b>${b(o[0], o[1])}:</b> ${b(o[2], o[3])}</li>`).join('');

  $('sinirliliklar').innerHTML = [
    ['OSM bina verisi Abbasağa, Cihannüma ve Dikilitaş’ta belirgin biçimde eksik.', 'OSM buildings are strongly under-mapped in Abbasağa, Cihannüma and Dikilitaş.'],
    ['Park girişleri, sınır boyunca 20 m aralıklı noktalarla temsil edildi; gerçek kapılar OSM’de yok.', 'Park gates are approximated by points every 20 m along the boundary; real gates are not in OSM.'],
    ['Eğim ve merdivenler yürüme mesafesine ağırlık olarak eklenmedi.', 'Slope and stairs are not weighted in walking distance.'],
    ['Kişi başı değerler mahalle sınırına duyarlıdır (değişebilir alan birimi sorunu).', 'Per-capita values depend on administrative boundaries (modifiable areal unit problem).'],
    ['Park kalitesi (donatı, gölge, bakım) ölçülmedi.', 'Park quality (equipment, shade, maintenance) was not measured.']
  ].map((s) => `<li style="margin-bottom:8px">${b(s[0], s[1])}</li>`).join('');

  $('gelecek').innerHTML = [
    ['Saha çalışması veya belediye verisiyle gerçek park girişleri', 'Real park gates from field work or municipal data'],
    ['Sayısal yükseklik modeliyle eğim ağırlıklı yürüme süresi', 'Slope-weighted walking time with a digital elevation model'],
    ['Adres verisiyle bina bazında nüfus', 'Building-level population from address data'],
    ['Beşiktaş’ın 23 mahallesinin tamamına genişletme', 'Extension to all 23 quarters of Beşiktaş'],
    ['PostgreSQL/PostGIS ile canlı veri sunumu', 'Live data serving with PostgreSQL/PostGIS']
  ].map((s) => `<li style="margin-bottom:8px">${b(s[0], s[1])}</li>`).join('');

  $('indir').innerHTML = [
    ['files/GreenAccess_Sunum.pdf', 'Sunum (İngilizce, 19 slayt)', 'Presentation (English, 19 slides)', 'PDF · 2,8 MB'],
    ['files/greenaccess.gpkg', 'Tüm analiz katmanları', 'All analysis layers', 'GeoPackage · 2,1 MB'],
    ['files/mahalle_ozet.csv', 'Mahalle karşılaştırma tablosu', 'Quarter comparison table', 'CSV'],
    ['files/parklar.csv', 'Park listesi', 'Park list', 'CSV'],
    ['files/greenaccess_analiz.py', 'QGIS analiz betiği', 'QGIS analysis script', 'PyQGIS'],
    ['files/overpass_sorgulari.txt', 'Overpass Turbo sorguları', 'Overpass Turbo queries', 'TXT']
  ].map((d) => `<a href="${d[0]}">${b(d[1], d[2])}<small>${d[3]}</small></a>`).join('');

  /* ---------------- galeri ---------------- */
  const GALERI = [
    { img: 'map1', s: ['Yeşil alanlar', 'Green areas'], h: ['A · Yeşil alanların sınıflandırılması', 'A · Classifying green areas'],
      sayi: '47,8 ha', sayiEn: '47.8 ha', alt: ['çalışma alanındaki kamusal park alanı', 'of public park area in the study area'],
      p: ['OSM etiketlerine göre altı sınıf: kamusal park/oyun alanı, saray/kasır bahçesi, bahçe, koru, çim ve mezarlık. İç içe poligonlar birleştirildi. 15 kamusal parkın yalnızca 7’si WHO’nun 0,5 ha ölçütünü karşılıyor; Yıldız Parkı tek başına 37,9 ha.',
          'Six classes from OSM tags: public park/playground, palace garden, garden, woodland, grass and cemetery. Overlapping polygons were dissolved. Only 7 of the 15 public parks meet WHO’s 0.5 ha size; Yıldız Parkı alone is 37.9 ha.'] },
    { img: 'map2', s: ['Tampon', 'Buffer'], h: ['C · 300 m ve 500 m tampon bölgeler', 'C · 300 m and 500 m buffers'],
      sayi: '%96,7', sayiEn: '96.7%', alt: ['çalışma alanının 300 m tampon içinde kalan kısmı', 'of the study area within the 300 m buffer'],
      p: ['QGIS Buffer aracıyla parkların çevresinde 300 m ve 500 m tampon oluşturuldu (birleştirilmiş). 500 m tampon alanın tamamını kapsıyor. Dağınık küçük parklar yüzünden kuş uçuşu analiz neredeyse tam erişim gösteriyor.',
          'The QGIS Buffer tool created dissolved 300 m and 500 m buffers around parks. The 500 m buffer covers the whole area. Because small parks are scattered, the straight-line analysis suggests almost full access.'] },
    { img: 'map3', s: ['Kuş uçuşu', 'Straight line'], h: ['D1 · Kuş uçuşu mesafeye göre erişim', 'D1 · Access by straight-line distance'],
      sayi: '%95,6', sayiEn: '95.6%', alt: ['yerleşim hücresi ≤300 m', 'of residential cells within 300 m'],
      p: ['848 yerleşim hücresinin (50 m altıgen) merkezinden en yakın kamusal parka kuş uçuşu mesafe. Hiçbir hücre 500 m’den uzak değil.',
          'Straight-line distance from the centre of 848 residential cells (50 m hexagons) to the nearest public park. No cell is farther than 500 m.'] },
    { img: 'map4', s: ['Yürüme', 'Walking'], h: ['D2 · Yol ağı üzerinden yürüme mesafesi', 'D2 · Walking distance on the street network'],
      sayi: '%77,0', sayiEn: '77.0%', alt: ['yerleşim hücresi ≤300 m yürüme', 'of residential cells within a 300 m walk'],
      p: ['2.830 yürünebilir OSM yolundan graf kuruldu; park sınırları boyunca 1.210 erişim noktası sanal bir kaynağa bağlandı ve tek bir Dijkstra çalıştırmasıyla her hücrenin en yakın parka yürüme mesafesi hesaplandı. Çırağan Caddesi ve güney Cihannüma’da düşük erişim cepleri çıkıyor.',
          'A graph was built from 2,830 walkable OSM ways; 1,210 access points along park edges were linked to a virtual source and one Dijkstra run gave every cell its walking distance to the nearest park. Low-access pockets appear along Çırağan Caddesi and in southern Cihannüma.'] },
    { img: 'map5', s: ['Binalar', 'Buildings'], h: ['B · Bina bazında erişim', 'B · Building-level access'],
      sayi: '%77,9', sayiEn: '77.9%', alt: ['OSM binası ≤300 m yürüme (1.109 bina)', 'of OSM buildings within a 300 m walk (1,109)'],
      p: ['Aynı ağ analizi 1.109 OSM binası için yapıldı. Sonuç grid ile neredeyse aynı (%77,9 – %77,0); bu, bina verisinin eksik olduğu yerlerde gridin güvenilir bir vekil olduğunu gösteriyor.',
          'The same network analysis was run for 1,109 OSM buildings. The result matches the grid (77.9% vs 77.0%), showing that the grid is a reliable proxy where buildings are missing.'] }
  ];
  let galeriSecili = 0;
  function galeriCiz() {
    $('sekmeler').innerHTML = GALERI.map((g, i) => `<button type="button" role="tab" aria-selected="${i === galeriSecili}" data-i="${i}">${b(g.s[0], g.s[1])}</button>`).join('');
    const g = GALERI[galeriSecili];
    $('galeriImg').src = `img/${g.img}.jpg`;
    $('galeriImg').alt = g.h[0];
    $('galeriLink').href = `img/${g.img}_full.jpg`;
    $('galeriMetin').innerHTML = `<h3>${b(g.h[0], g.h[1])}</h3><div class="buyuk">${b(g.sayi, g.sayiEn)}</div><p style="margin-bottom:18px">${b(g.alt[0], g.alt[1])}</p><p>${b(g.p[0], g.p[1])}</p><p style="font-size:14px"><a href="img/${g.img}_full.jpg">${b('Haritayı tam boyut aç (lejant, ölçek, kuzey oku)', 'Open the full map (legend, scale, north arrow)')}</a></p>`;
    $('sekmeler').querySelectorAll('button').forEach((x) => x.addEventListener('click', () => { galeriSecili = +x.dataset.i; galeriCiz(); }));
  }

  /* ---------------- ipucu (tooltip) ---------------- */
  const ip = $('ipucu');
  function ipucu(el, html) {
    el.addEventListener('mouseenter', (e) => { ip.innerHTML = html(); ip.hidden = false; tasi(e); });
    el.addEventListener('mousemove', tasi);
    el.addEventListener('mouseleave', () => { ip.hidden = true; });
  }
  function tasi(e) { ip.style.left = Math.min(e.clientX + 14, innerWidth - 270) + 'px'; ip.style.top = (e.clientY + 14) + 'px'; }

  /* ---------------- grafikler ---------------- */
  let olcut = 'ag';
  const lejHtml = () => [[1, '≤300 m'], [2, '300–500 m'], [3, '>500 m']].map((k) => `<span><i style="background:${RENK[k[0]]}"></i>${k[1]}</span>`).join('');
  const sinif = (o, t) => { const p3 = t === 'ag' ? o.ag_300_yuzde : o.kus_300_yuzde; const p5 = t === 'ag' ? o.ag_500_yuzde : o.kus_500_yuzde; return [p3, +(p5 - p3).toFixed(1), +(100 - p5).toFixed(1)]; };
  const yig = (pay) => `<div class="yig">${pay.map((v, i) => v > 0 ? `<div data-k="${i + 1}" style="flex:${v};background:${RENK[i + 1]}"></div>` : '').join('')}</div>`;

  function grafikler() {
    $('lej1').innerHTML = lejHtml(); $('lej2').innerHTML = lejHtml();
    // karşılaştırma
    const satirlar = [['kus', 'Kuş uçuşu', 'Straight line'], ['ag', 'Yürüme', 'Walking']];
    $('grafKarsi').innerHTML = satirlar.map((s) => `<div class="satir" data-t="${s[0]}"><span>${b(s[1], s[2])}</span>${yig(sinif(TOP, s[0]))}<span class="say">${fmt(sinif(TOP, s[0])[0], 1)}%</span></div>`).join('');
    // mahalleler
    $('grafMahalle').innerHTML = MAH.concat([TOP]).map((o) => `<div class="satir" data-m="${o.mahalle}"><span${o === TOP ? ' style="font-weight:700"' : ''}>${o === TOP ? b('Toplam', 'Total') : kisa(o.mahalle)}</span>${yig(sinif(o, olcut))}<span class="say">${fmt(sinif(o, olcut)[0], 0)}%</span></div>`).join('');
    // kişi başı
    const M = 20;
    $('grafKisi').innerHTML = MAH.concat([TOP]).map((o) => {
      const v = o.kisi_basi_park_m2, w = Math.min(v, M) / M * 100, ok = v >= 10;
      return `<div class="satir" data-m="${o.mahalle}"><span${o === TOP ? ' style="font-weight:700"' : ''}>${o === TOP ? b('Toplam', 'Total') : kisa(o.mahalle)}</span><div class="cub"><div style="width:${w}%${o === TOP ? ';background:#6b7f72' : ''}">${v > M ? '<span class="kir"></span>' : ''}</div><div class="ref" style="left:50%"></div></div><span class="say">${fmt(v, 1)} <span aria-label="${ok ? 'ok' : 'below'}">${ok ? '✓' : '✗'}</span></span></div>`;
    }).join('') + `<div class="eksen"><div></div><div>${[0, 5, 10, 15, 20].map((t) => `<span style="left:${t / M * 100}%">${t}${t === 20 ? '+' : ''}</span>`).join('')}</div><div>m²</div></div>`;
    // ipuçları
    document.querySelectorAll('#grafKarsi .satir, #grafMahalle .satir').forEach((r) => {
      r.querySelectorAll('.yig div').forEach((d) => {
        const o = r.dataset.m ? OZET.find((x) => x.mahalle === r.dataset.m) : TOP;
        const t = r.dataset.t || olcut, k = +d.dataset.k, v = sinif(o, t)[k - 1];
        const en = document.documentElement.lang === 'en';
        ipucu(d, () => `<b>${o === TOP ? (en ? 'Total' : 'Toplam') : kisa(o.mahalle)}</b><br>${['≤300 m', '300–500 m', '>500 m'][k - 1]} · ${t === 'ag' ? (en ? 'walking' : 'yürüme') : (en ? 'straight line' : 'kuş uçuşu')}<br>${fmt(v, 1)}% ${en ? 'of residential cells' : 'yerleşim hücresi'}`);
      });
    });
    document.querySelectorAll('#grafKisi .satir').forEach((r) => {
      const o = OZET.find((x) => x.mahalle === r.dataset.m);
      const en = () => document.documentElement.lang === 'en';
      ipucu(r, () => `<b>${o === TOP ? (en() ? 'Total' : 'Toplam') : kisa(o.mahalle)}</b><br>${en() ? 'Park area' : 'Park alanı'}: ${fmt(o.park_alani_m2)} m²<br>${en() ? 'Population' : 'Nüfus'}: ${fmt(o.nufus_2025)}<br>${en() ? 'Per person' : 'Kişi başı'}: ${fmt(o.kisi_basi_park_m2, 2)} m²`);
    });
  }
  document.querySelectorAll('.anahtar button').forEach((x) => x.addEventListener('click', () => {
    olcut = x.dataset.o;
    document.querySelectorAll('.anahtar button').forEach((y) => y.setAttribute('aria-pressed', String(y === x)));
    grafikler();
  }));

  /* ---------------- tablolar ---------------- */
  function tablolar() {
    $('alanTablo').innerHTML = MAH.concat([TOP]).map((o) => `<tr${o === TOP ? ' class="tot"' : ''}><td>${o === TOP ? b('Toplam', 'Total') : kisa(o.mahalle)}</td><td class="n">${fmt(o.alan_ha, 2)}</td><td class="n">${fmt(o.nufus_2025)}</td><td class="n">${fmt(o.yogunluk_kisi_ha, 1)}</td></tr>`).join('');
    $('kaliteTablo').innerHTML = MAH.concat([TOP]).map((o) => `<tr${o === TOP ? ' class="tot"' : ''}><td>${o === TOP ? b('Toplam', 'Total') : kisa(o.mahalle)}</td><td class="n">${fmt(o.osm_bina_sayisi)}</td><td class="n"${o.osm_bina_yogunlugu_ha < 5 && o !== TOP ? ' style="color:#b3261e;font-weight:700"' : ''}>${fmt(o.osm_bina_yogunlugu_ha, 1)}</td><td class="n">${fmt(o.yogunluk_kisi_ha, 0)}</td></tr>`).join('');
    const bas = [['Mahalle', 'Quarter'], ['≤300 m yürüme', '≤300 m walk'], ['≤500 m yürüme', '≤500 m walk'], ['WHO', 'WHO'], ['Ort. yürüme', 'Mean walk'], ['m²/kişi', 'm²/person']];
    $('ozetTablo').innerHTML = `<thead><tr>${bas.map((h, i) => `<th${i ? ' class="n"' : ''}>${b(h[0], h[1])}</th>`).join('')}</tr></thead><tbody>` +
      MAH.concat([TOP]).map((o) => `<tr${o === TOP ? ' class="tot"' : ''}><td>${o === TOP ? b('Toplam', 'Total') : kisa(o.mahalle)}</td><td class="n">${fmt(o.ag_300_yuzde, 1)}%</td><td class="n">${fmt(o.ag_500_yuzde, 1)}%</td><td class="n">${fmt(o.who_300_05ha_yuzde, 1)}%</td><td class="n">${fmt(o.ort_ag_mesafe_m)} m</td><td class="n"${o.kisi_basi_park_m2 < 10 ? ' style="color:#b3261e;font-weight:700"' : ''}>${fmt(o.kisi_basi_park_m2, 2)}</td></tr>`).join('') + '</tbody>';
  }

  /* ---------------- bulgular (rakamlar OZET'ten) ---------------- */
  function bulgular() {
    const yildizHaric = (() => { let a = 0, n = 0; MAH.forEach((o) => { if (!o.mahalle.startsWith('Yıldız')) { a += o.park_alani_m2; n += o.nufus_2025; } }); return a / n; })();
    const ab = OZET.find((o) => o.mahalle.startsWith('Abbasağa')), dk = OZET.find((o) => o.mahalle.startsWith('Dikilitaş'));
    $('bulgular').innerHTML = [
      [['Yakın ama küçük', 'Close but small'], [`Parkların ortanca büyüklüğü 0,30 ha. Dikilitaş’ta hücrelerin %${fmt(dk.ag_300_yuzde, 0)}’si bir parka 300 m’de yürüyerek ulaşıyor, ama WHO büyüklüğündeki bir parka kuş uçuşu 300 m’de yalnızca %${fmt(dk.who_300_05ha_yuzde, 0)}’i ulaşıyor.`, `Median park size is 0.30 ha. In Dikilitaş ${fmt(dk.ag_300_yuzde, 0)}% of cells reach a park within a 300 m walk, but only ${fmt(dk.who_300_05ha_yuzde, 0)}% are within 300 m of a WHO-size park.`]],
      [['Ağ analizi şart', 'Network analysis matters'], ['Saray duvarları, ana yollar ve sokak dokusu, tampon analizinin göremediği düşük erişim cepleri yaratıyor: hücrelerin beşte biri yürüme mesafesiyle bir sınıf düşüyor.', 'Palace walls, main roads and street layout create low-access pockets that buffers cannot show: one in five cells drops a class with walking distance.']],
      [['Ortalama yanıltıcı', 'The average misleads'], [`Çalışma alanı ortalaması ${fmt(TOP.kisi_basi_park_m2, 2)} m²/kişi ile standardı aşıyor gibi görünüyor; Yıldız Mahallesi hariç tutulunca ${fmt(yildizHaric, 2)} m²/kişiye düşüyor.`, `The study-area average of ${fmt(TOP.kisi_basi_park_m2, 2)} m²/person seems to exceed the standard; without Yıldız quarter it drops to ${fmt(yildizHaric, 2)} m²/person.`]],
      [['Sınır etkisi', 'Boundary effect'], [`Abbasağa Parkı idari olarak Cihannüma’da. Bu yüzden Abbasağa’da yürüme erişimi %${fmt(ab.ag_300_yuzde, 0)} iken kişi başı park alanı yalnızca ${fmt(ab.kisi_basi_park_m2, 2)} m².`, `Abbasağa Parkı lies administratively in Cihannüma, so Abbasağa has ${fmt(ab.ag_300_yuzde, 0)}% walking access yet only ${fmt(ab.kisi_basi_park_m2, 2)} m² of park per person.`]]
    ].map((x) => `<div class="bulgu"><h3>${b(x[0][0], x[0][1])}</h3><p>${b(x[1][0], x[1][1])}</p></div>`).join('');
  }

  /* ---------------- kopyala ---------------- */
  $('kopyala').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText($('sorgu').textContent); $('kopyala').innerHTML = b('Kopyalandı ✓', 'Copied ✓'); }
    catch (e) { $('kopyala').innerHTML = b('Seçip kopyalayın', 'Select and copy'); }
  });

  function ciz() { galeriCiz(); grafikler(); tablolar(); bulgular(); }
  dilAyarla(document.documentElement.lang === 'en' ? 'en' : 'tr');
  addEventListener('hashchange', () => { if (location.hash === '#en' || location.hash === '#tr') dilAyarla(location.hash.slice(1)); });
}
