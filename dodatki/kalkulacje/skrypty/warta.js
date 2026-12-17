// WARTA eAgent (Warta Ochrona) — strona „Konfiguracja wariantu” kalkulacji-szablonu.
// Na podstawie skryptu Andrzeja (warta.js). Adres API strony (__wcfg.page) Sebastian odczytuje z ruchu sieciowego.
// Tylko liczy i drukuje kalkulację — nie składa wniosku.
const sleep = ms => new Promise(r => setTimeout(r, ms));
window.__wcfg = window.__wcfg || {};
const WH = () => ({'Accept': 'application/json, text/plain, */*', 'Content-Type': 'application/json;charset=UTF-8', 'eagent.lang': 'pl',
  'X-XSRF-TOKEN': decodeURIComponent((document.cookie.match(/XSRF-TOKEN=([^;]+)/) || [, ''])[1])});
window.wact = async (widget, action, data) => {
  const r = await fetch(__wcfg.page, {method: 'POST', credentials: 'include', headers: WH(),
    body: JSON.stringify({widgetAction: {widgetIdentifier: widget, action, data: JSON.stringify(data)}, approvalFieldAction: null})});
  return r.status;
};
// Słownik zawodów: GET /life/api/rest/dictionary/PROFESSION/entries?aid=…&element=<nazwa>
window.wzawod = async nazwa => {
  const r = await fetch('/life/api/rest/dictionary/PROFESSION/entries?aid=' + __wcfg.aid + '&element=' + encodeURIComponent(nazwa),
    {credentials: 'include', headers: WH()});
  return (await r.text()).slice(0, 300000);
};
// Osoba (data dd-mm-rrrr). Przeładowanie strony robi Sebastian.
window.wperson = async (fn, ln, dob, prof, cls) => {
  const d = {firstName: fn, lastName: ln, pesel: null, calculationWithoutPesel: true, insurer: true, birthDate: dob,
    tariff: {profession: prof, professionRiskClass: cls}, citiClientId: null, citizenship: 'PL', genderCode: null};
  const a = await wact('insuredBaseWidget-1-INSURED', 'savePerson', d);
  const b = await wact('insuredBaseWidget-1-INSURED', 'accept', d);
  return [a, b];
};
const wtable = () => [...document.querySelectorAll('table')].find(t => /Śmierć ubezpieczonego/.test(t.innerText));
window.rowOf = l => { const t = wtable(); if (!t) return null;
  return [...t.rows].find(r => r.cells.length >= 2 && r.cells[0].innerText.split('\n')[0].trim() === l); };
// 2.46.5: liczy się ostatnia kolumna (wariant bez krzyżyka); przy jednej kolumnie — jedyna
const lastc = r => r.cells[r.cells.length - 1];
const need = l => { const r = rowOf(l); if (!r) throw new Error('Warta: nie widzę wiersza „' + l + '” — czy otwarta jest strona Konfiguracja wariantu?'); return r; };
// 2.46.2: listy rozwijane Warty mają wartości typu „number:20000” — szukam opcji po wartości albo cyfrach w tekście;
// pole tekstowe ustawiam natywnym setterem (Angular), a gdy sumy nie ma na liście — błąd z listą dostępnych, nie cicha pomyłka.
const digits = x => String(x == null ? '' : x).replace(/[^\d]/g, '');
window.wsetR = async (l, v) => { const c = lastc(need(l));
  const e = c.querySelector('select') || c.querySelector('input[type=text]') || c.querySelector('input:not([type=checkbox])');
  if (!e) throw new Error('Warta: w wierszu „' + l + '” nie ma pola do wpisania sumy.');
  if (e.tagName === 'SELECT') {
    const want = digits(String(v).replace(/^number:/, ''));
    const o = [...e.options].find(o => o.value === String(v)) || [...e.options].find(o => digits(o.value) === want) ||
              [...e.options].find(o => digits(o.text) === want);
    if (!o) throw new Error('Warta: w wierszu „' + l + '” nie ma do wyboru ' + want + ' — dostępne: ' +
                            [...e.options].map(o => o.text.trim()).filter(Boolean).slice(0, 30).join(', '));
    e.value = o.value; ['input', 'change'].forEach(x => e.dispatchEvent(new Event(x, {bubbles: true})));
  } else {
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
    e.focus(); set.call(e, String(v)); ['input', 'change', 'blur'].forEach(x => e.dispatchEvent(new Event(x, {bubbles: true})));
  }
  await sleep(__wcfg.wait || 3500); };
// 2.46.5: [pierwsza, ostatnia kolumna] — po usunięciu zbędnego wariantu zostaje jedna kolumna, wtedy obie pozycje to ta sama
window.wcheck = l => { const a = [...need(l).querySelectorAll('checkbox input')].map(i => i.checked); return [a[0], a[a.length - 1]]; };
window.wtoggle = async (l, col) => { const ls = need(l).querySelectorAll('checkbox label.checkradio-label'); ls[Math.min(col, ls.length - 1)].click(); await sleep(__wcfg.wait || 3500); };
window.wtot = () => { const t = document.body.innerText; const i = t.indexOf('Porównywarka Wariantów'); return i < 0 ? '' : t.slice(i + 22, i + 140).replace(/\s+/g, ' '); };
window.rowsInfo = () => { const t = wtable(); if (!t) return [];
  return [...t.rows].filter(r => r.cells.length >= 2).map(r => { const c = lastc(r); const i = c.querySelector('input[type=text],select');
    const k = c.querySelector('checkbox input'); const p = (c.innerText.match(/[\d  ]+,\d\d zł/g) || []).pop();
    return {nazwa: r.cells[0].innerText.split('\n')[0].trim().slice(0, 80), wl: k ? k.checked : null, wartosc: i ? i.value : '', cena: p || ''}; })
    .filter(x => x.wl === true || /^Śmierć ubezpieczonego$|^Okres|Częstotliwo|[Ss]kładk/.test(x.nazwa)); };
// 2.45: częstotliwość składki z całej strony (select/tekst przy „Częstotliwość”), żeby liczyć składkę miesięczną
window.wfreq = () => { const r = [...document.querySelectorAll('tr, .row, div')].find(x => /^\s*Częstotliwo/i.test(x.innerText || '') && x.querySelector('select'));
  const sel = r ? r.querySelector('select') : null;
  return sel && sel.options[sel.selectedIndex] ? (sel.options[sel.selectedIndex].text + ' ' + sel.value).replace(/\s+/g, ' ').trim() : ''; };
const PZR = 'Poważne zachorowanie ubezpieczonego - wariant rozszerzony - katalog A';
const TU = 'Powstanie trwałego uszczerbku na zdrowiu ubezpieczonego w wyniku wypadku';
// c = {years, life, pz, tu, szpital}; wyłącza śmierć NW i dodatki spoza analizy (leczenie specjalistyczne, szpital…), włącza PZ
// rozszerzony i uszczerbek. Uszczerbek w Warcie maks. 100 000 zł — wyżej: „poważne uszczerbki” na nadwyżkę ponad 100 000 zł z analizy (2.45.2).
const TU_MAX = 100000;
// 2.45.8: w eAgencie to „Powstanie znacznego trwałego uszczerbku na zdrowiu ubezpieczonego w wyniku wypadku” (dziennik 06.12)
const POW = /(poważn|znaczn)\S*\s.*(uszczerb|uszkodz)|(uszczerb|uszkodz).*(poważn|znaczn)/i;
const wlabels = () => { const t = wtable(); return t ? [...t.rows].filter(r => r.cells.length >= 2).map(r => r.cells[0].innerText.split('\n')[0].trim()) : []; };
// 2.46.2: czy w tabeli naprawdę stoją sumy, o które prosiłem (Warta potrafiła zostawić szablon i podać jego składkę).
window.wverify = c => {
  const got = {}; for (const r of rowsInfo()) got[r.nazwa] = r;
  const pow = wlabels().find(l => POW.test(l) && l !== TU && !/dla aktywnych/i.test(l));
  const want = [['Śmierć ubezpieczonego', c.life]];
  if (c.pz > 0) want.push([PZR, c.pz]);
  if (c.tu > 0) want.push([TU, Math.min(c.tu, TU_MAX)]);
  if (c.tu > TU_MAX && pow) want.push([pow, c.tu - TU_MAX]);
  const bad = [];
  for (const [l, v] of want) {
    const r = got[l.slice(0, 80)]; const d = digits(r && r.wartosc);
    if (!r) bad.push(l.slice(0, 40) + ': wiersz wyłączony');
    else if (d !== String(v) && d !== String(v / 100)) bad.push(l.slice(0, 40) + ': jest „' + (r.wartosc || '—') + '”, miało być ' + v);
  }
  return bad;
};
window.wconf1 = async c => {
  // 2.45.6: po przeładowaniu tabela wariantów dochodzi z opóźnieniem — czekam do 30 s; gdy jej brak, pokazuję, co widać
  const OKRES = 'Okres ubezpieczenia umowy podstawowej';
  for (let n = 0; n < 60 && !rowOf(OKRES); n++) await sleep(500);
  if (!rowOf(OKRES)) throw new Error('Warta: po 30 s nie widzę wiersza „' + OKRES + '”. Strona: ' + location.pathname + location.hash.slice(0, 120) +
    ' — wiersze tabeli: ' + (wlabels().slice(0, 12).join(' | ') || 'brak tabeli') + ' — początek strony: ' +
    (document.body.innerText || '').replace(/\s+/g, ' ').slice(0, 700));
  await wsetR('Okres ubezpieczenia umowy podstawowej', 'number:' + c.years); await wsetR('Śmierć ubezpieczonego', String(c.life));
  if (wcheck('Śmierć ubezpieczonego w wyniku wypadku')[1]) await wtoggle('Śmierć ubezpieczonego w wyniku wypadku', 1);
  const pow = wlabels().find(l => POW.test(l) && l !== TU && !/dla aktywnych/i.test(l));
  const keep = l => l === PZR || l === TU || /^Śmierć ubezpieczonego$/.test(l) || (c.szpital && /szpital/i.test(l)) || (pow && l === pow && c.tu > TU_MAX);
  // Wyłączenie wiersza potrafi schować/przebudować inne (np. szpital w wyniku choroby znika razem z „pobytem w szpitalu”),
  // więc po każdym kliknięciu czytam listę od nowa i pomijam wiersze, których już nie ma (2.45.4).
  for (let n = 0; n < 40; n++) {
    const l = wlabels().find(x => !keep(x) && wlabels().includes(x) && wcheck(x)[1]);
    if (!l) break;
    await wtoggle(l, 1);
  }
  if (c.pz > 0) { if (!wcheck(PZR)[1]) await wtoggle(PZR, 1); await wsetR(PZR, String(c.pz)); }
  else if (wcheck(PZR)[1]) await wtoggle(PZR, 1);
  if (c.tu > 0) { if (!wcheck(TU)[1]) await wtoggle(TU, 1); await wsetR(TU, String(Math.min(c.tu, TU_MAX))); }
  if (c.tu > TU_MAX) {
    if (!pow) throw new Error('Warta: uszczerbek ' + c.tu + ' zł > 100 000 zł, a nie widzę wiersza „poważne uszczerbki”. Wiersze z „uszczerb”: ' +
      wlabels().filter(l => /uszczerb|uszkodz/i.test(l)).join(' | '));
    if (!wcheck(pow)[1]) await wtoggle(pow, 1); await wsetR(pow, String(c.tu - TU_MAX));   // tylko nadwyżka ponad 100 000 (Andrzej, 04.12)
  }
  return {razem: wtot(), wiersze: rowsInfo(), czestotliwosc: wfreq()};
};
// 2.46.3: wariant „jak człowiek” — skrypt przygotowuje wiersze (włącza/wyłącza) i zaznacza pola z sumami,
// a sumy wpisuje Sebastian prawdziwymi naciśnięciami klawiszy (Playwright). Potem wresult sprawdza tabelę.
window.wconfA = async c => {
  const OKRES = 'Okres ubezpieczenia umowy podstawowej';
  for (let n = 0; n < 60 && !rowOf(OKRES); n++) await sleep(500);
  if (!rowOf(OKRES)) throw new Error('Warta: po 30 s nie widzę wiersza „' + OKRES + '”. Wiersze: ' + (wlabels().slice(0, 12).join(' | ') || 'brak tabeli'));
  await wsetR(OKRES, 'number:' + c.years);
  if (rowOf('Śmierć ubezpieczonego w wyniku wypadku') && wcheck('Śmierć ubezpieczonego w wyniku wypadku')[1]) await wtoggle('Śmierć ubezpieczonego w wyniku wypadku', 1);
  const pow = wlabels().find(l => POW.test(l) && l !== TU && !/dla aktywnych/i.test(l));
  const keep = l => l === PZR || l === TU || /^Śmierć ubezpieczonego$/.test(l) || (c.szpital && /szpital/i.test(l)) || (pow && l === pow && c.tu > TU_MAX);
  for (let n = 0; n < 40; n++) {
    const l = wlabels().find(x => !keep(x) && wcheck(x)[1]);
    if (!l) break;
    await wtoggle(l, 1);
  }
  if (c.pz > 0) { if (!wcheck(PZR)[1]) await wtoggle(PZR, 1); } else if (wcheck(PZR)[1]) await wtoggle(PZR, 1);
  if (c.tu > 0 && !wcheck(TU)[1]) await wtoggle(TU, 1);
  if (c.tu > TU_MAX) {
    if (!pow) throw new Error('Warta: uszczerbek ' + c.tu + ' zł > 100 000 zł, a nie widzę wiersza „poważne uszczerbki”.');
    if (!wcheck(pow)[1]) await wtoggle(pow, 1);
  }
  const want = [['Śmierć ubezpieczonego', c.life]];
  if (c.pz > 0) want.push([PZR, c.pz]);
  if (c.tu > 0) want.push([TU, Math.min(c.tu, TU_MAX)]);
  if (c.tu > TU_MAX) want.push([pow, c.tu - TU_MAX]);
  return want.map(([l, v], i) => { const cell = lastc(need(l));
    const e = cell.querySelector('select') || cell.querySelector('input[type=text]') || cell.querySelector('input:not([type=checkbox])');
    if (!e) throw new Error('Warta: w wierszu „' + l + '” nie ma pola sumy.');
    e.setAttribute('data-seb', 'k' + i);
    return {label: l, v: v, tag: e.tagName, sel: '[data-seb="k' + i + '"]', html: cell.innerHTML.replace(/\s+/g, ' ').slice(0, 400)}; });
};
// 2.46.4: okienka (modal) eAgenta przykrywają pola sum. Zamykam tylko okienka informacyjne (×, OK, Zamknij, Rozumiem);
// nigdy nic, co akceptuje, zatwierdza, wysyła albo zapisuje. Okienko „ładowania” bez przycisków — czekam, aż zniknie.
const WM_BAD = /akcept|zgod|zgadzam|podp|wyślij|wysył|zatwierd|regulamin|oświadcz|zapłać|płat|zawrzyj|zawarc|wniosek|polis|zapisz|potwierd|dalej|kontynuuj|tak/i;
const WM_OK = /^(×|x|ok|zamknij|rozumiem|anuluj|wróć|powrót)$/i;
const wmodals = () => [...document.querySelectorAll('.modal.in, .modal.show, [role=dialog]')].filter(m => {
  const r = m.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(m).visibility !== 'hidden' && getComputedStyle(m).display !== 'none'; });
window.wmodalClear = async () => {
  const seen = [];
  for (let n = 0; n < 40; n++) {
    const ms = wmodals();
    if (!ms.length) return {ok: true, okienka: seen};
    const m = ms[ms.length - 1];
    const text = (m.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 300);
    const btns = [...m.querySelectorAll('button, a.btn, [data-dismiss], .close')].filter(b => b.offsetParent !== null);
    if (!btns.length) { if (n === 0) seen.push('(czekam) ' + text); await sleep(500); continue; }
    const lbl = b => ((b.innerText || b.getAttribute('aria-label') || b.title || '').trim());
    const close = btns.find(b => b.matches('.close, [data-dismiss=modal], [aria-label=Close], [aria-label=Zamknij]') && !WM_BAD.test(lbl(b)))
               || btns.find(b => WM_OK.test(lbl(b)) && !WM_BAD.test(lbl(b)));
    if (!close) return {ok: false, okienka: seen, tekst: text, przyciski: btns.map(lbl).filter(Boolean).slice(0, 8)};
    seen.push(text + ' → „' + (lbl(close) || '×') + '”');
    close.click();
    await sleep(800);
  }
  const m = wmodals().pop();
  return {ok: false, okienka: seen, tekst: m ? (m.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 300) : '', przyciski: []};
};
// 2.46.5: sumy przez to samo zapytanie, które wysyła strona (saveRisk w widżecie porównywarki) — diagnoza z przeglądarki 17.12.
// saveRisk po kolei dla wariantu z ostatniej kolumny; weryfikacja po przeładowaniu.
const WVW = 'variantsComparisonWidget-1-INSURED';
// 2.46.7: id pól to „{variantId}-{kod}-INPUT” / „…-CHECKBOX”; śmierć (ZU) jest obowiązkowa i nie ma checkboxa — szukam po obu
const WID = /^(\d+)-([A-Z0-9_]+)-(INPUT|CHECKBOX)$/;
const wids = el => [...(el || document).querySelectorAll('[id]')].map(e => e.id.match(WID)).filter(Boolean);
const wvids = () => { const t = wtable(); return [...new Set(wids(t).map(m => m[1]))]; };
// 2.46.6: bez usuwania kolumn (removeVariant dawał HTTP 500) — sumy idą do wariantu z OSTATNIEJ kolumny, tego, którego składkę czytamy.
window.wvid = () => {
  const r = rowOf('Śmierć ubezpieczonego');
  const own = r ? wids(lastc(r)) : [];
  const ids = wvids();
  const vid = own.length ? own[0][1] : ids[ids.length - 1];
  if (!vid) { const t = wtable();
    throw new Error('Warta: nie widzę identyfikatora wariantu. Id pól w tabeli: ' +
      ([...(t || document).querySelectorAll('[id]')].map(e => e.id).filter(x => /\d{5}/.test(x)).slice(0, 12).join(', ') || 'brak')); }
  return {vid: vid, kolumny: ids.length};
};
// odpowiedź serwera przy błędzie — do dziennika
window.wact2 = async (widget, action, data) => {
  const r = await fetch(__wcfg.page, {method: 'POST', credentials: 'include', headers: WH(),
    body: JSON.stringify({widgetAction: {widgetIdentifier: widget, action, data: JSON.stringify(data)}, approvalFieldAction: null})});
  return {status: r.status, text: r.status >= 400 ? (await r.text()).replace(/\s+/g, ' ').slice(0, 300) : ''};
};
// 2.46.8: wysyłka jak strona — $http z AngularJS (sam dodaje XSRF), inaczej fetch; z odpowiedzi: komunikaty i czy jest w niej nasza suma
const wng = () => { try { return window.angular && angular.element(document.body).injector() ? angular.element(document.body).injector() : null; } catch (e) { return null; } };
const wmsgs = d => { const out = []; const walk = (x, depth) => { if (!x || typeof x !== 'object' || depth > 6 || out.length > 6) return;
    if (Array.isArray(x.messages)) for (const m of x.messages) out.push([m.type || m.severity || m.level, m.text || m.message || m.code || m.key].filter(Boolean).join(' '));
    for (const v of Object.values(x)) walk(v, depth + 1); };
  walk(d, 0); return [...new Set(out)].join(' | ').replace(/\s+/g, ' ').slice(0, 300); };
window.wpost = async (widget, action, data, sum) => {
  const body = {widgetAction: {widgetIdentifier: widget, action, data: JSON.stringify(data)}, approvalFieldAction: null};
  let status = 0, d = null, txt = '';
  const inj = wng();
  if (inj) {
    try { const r = await inj.get('$http').post(__wcfg.page, body); status = r.status; d = r.data; }
    catch (e) { status = (e && e.status) || 0; d = e && e.data; }
    try { const sc = angular.element(document.body).scope(); sc && sc.$applyAsync && sc.$applyAsync(); } catch (e) {}
  } else {
    const r = await fetch(__wcfg.page, {method: 'POST', credentials: 'include', headers: WH(), body: JSON.stringify(body)});
    status = r.status; txt = await r.text(); try { d = JSON.parse(txt); } catch (e) {}
  }
  if (!txt) { try { txt = JSON.stringify(d) || ''; } catch (e) { txt = ''; } }
  const flat = txt.replace(/[\s\u00a0]/g, '');
  return {status: status, msgs: wmsgs(d), echo: !!sum && flat.includes(sum), text: status >= 400 ? txt.replace(/\s+/g, ' ').slice(0, 300) : ''};
};
window.wrisks = vid => { const t = wtable(); if (!t) return [];
  return [...t.rows].filter(r => r.cells.length >= 2).map(r => {
    const m = wids(r).find(x => x[1] === String(vid)); if (!m) return null;
    const cb = r.querySelector('input[id="' + vid + '-' + m[2] + '-CHECKBOX"]');
    const i = lastc(r).querySelector('input[type=text]');
    return {nazwa: r.cells[0].innerText.split('\n')[0].trim(), kod: m[2], wl: cb ? cb.checked : true, obowiazkowe: !cb,
            suma: digits(i && i.value)}; }).filter(Boolean); };
window.wconfAPI = async (c, vid) => {
  const OKRES = 'Okres ubezpieczenia umowy podstawowej';
  for (let n = 0; n < 60 && !rowOf(OKRES); n++) await sleep(500);
  if (!rowOf(OKRES)) throw new Error('Warta: po 30 s nie widzę wiersza „' + OKRES + '”. Wiersze: ' + (wlabels().slice(0, 12).join(' | ') || 'brak tabeli'));
  await wsetR(OKRES, 'number:' + c.years);
  const want = {ZU: c.life};
  if (c.pz > 0) want.PZR_A_UNI = c.pz;
  if (c.tu > 0) want.NW1 = Math.min(c.tu, TU_MAX);
  if (c.tu > TU_MAX) want.NW = c.tu - TU_MAX;
  const rs = wrisks(vid), kody = rs.map(r => r.kod);
  for (const k of Object.keys(want)) if (!kody.includes(k))
    throw new Error('Warta: w wariancie ' + vid + ' nie ma ryzyka ' + k + ' — są: ' + kody.join(', '));
  const sent = [], odp = [];
  const save = async (k, chosen, sum) => {
    const r = await wpost(WVW, 'saveRisk', {variantId: Number(vid), riskCode: k, chosen: chosen, insuranceSum: String(sum || '')}, chosen ? String(sum) : '');
    odp.push(k + ': ' + r.status + (chosen ? (r.echo ? ', suma w odpowiedzi ✓' : ', sumy brak w odpowiedzi') : '') + (r.msgs ? ' — ' + r.msgs : ''));
    sent.push(k + (chosen ? '=' + sum : ' wył.') + (r.status >= 400 ? ' (HTTP ' + r.status + ')' : ''));
    if (r.status >= 400) throw new Error('Warta nie przyjęła zmiany ' + k + ' (HTTP ' + r.status + ': ' + r.text + '). Wysłane: ' + sent.join(', '));
  };
  for (const r of rs) if (r.wl && !r.obowiazkowe && !(r.kod in want) && !(c.szpital && /szpital/i.test(r.nazwa))) await save(r.kod, false, r.suma);
  for (const k of ['ZU', 'PZR_A_UNI', 'NW1', 'NW']) if (k in want) await save(k, true, want[k]);
  return {vid: vid, wyslane: sent, odpowiedzi: odp, adres: __wcfg.page, sposob: wng() ? 'angular' : 'fetch'};
};
window.wcfgGet = () => window.__wcfg;
window.wselect = async (l, v) => wsetR(l, 'number:' + v);
window.wresult = c => ({razem: wtot(), wiersze: rowsInfo(), czestotliwosc: wfreq(), bad: wverify(c)});
// 2.46.2: ustaw → sprawdź; gdy Warta nie przyjęła sum — jeszcze raz po chwili; dalej źle — błąd zamiast złej składki.
window.wconf = async c => {
  let res = await wconf1(c), bad = wverify(c);
  if (bad.length) { await sleep(3000); res = await wconf1(c); bad = wverify(c); }
  if (bad.length) throw new Error('Warta nie przyjęła sum (życie ' + c.life + ', choroby ' + c.pz + ', uszczerbek ' + c.tu + '): ' +
                                  bad.join(' · ') + '. Nie podaję składki, żeby nie pokazać złej kwoty.');
  res.sprawdzone = true;
  return res;
};
window.wpdf = async () => {
  const r = await fetch('/life/api/rest/print/' + __wcfg.calc + '/calculation/PDF?aid=' + __wcfg.aid, {credentials: 'include',
    headers: {'Accept': 'application/pdf, */*', 'X-XSRF-TOKEN': WH()['X-XSRF-TOKEN']}});
  return __pdf(r);
};
// ================================================================ 2.47.0 — stan serwera zamiast DOM
// Metoda sprawdzona na żywym eAgencie 17.12.2026: GET stanu strony „variants”, akcje widżetu porównywarki zwykłym fetch,
// wariant wybrany (chosen) ze stanu, grupy (szpital) przez saveRiskGroup, okres przez saveVariantHeader, weryfikacja i składka
// z ponownego GET stanu. Wszystko na stronie „Konfiguracja wariantu” — bez DALEJ, wniosku i zgód; tylko liczenie i wydruk.
// Stare funkcje DOM (wconf*, wsetR, wconfA…) zostają tylko jako martwy zapas — Sebastian ich nie wywołuje.
const VW = 'variantsComparisonWidget-1-INSURED';
const wsH = () => ({'Accept': 'application/json, text/plain, */*', 'Content-Type': 'application/json;charset=utf-8', 'eagent.lang': 'pl',
  'X-XSRF-TOKEN': decodeURIComponent((document.cookie.match(/XSRF-TOKEN=([^;]+)/) || [, ''])[1])});
const wsBase = () => '/life/api/rest/polon/page/' + __wcfg.calc + '/' + __wcfg.obj;
window.wsState = async () => {
  const r = await fetch(wsBase() + '/state/variants/VIEW?aid=' + __wcfg.aid, {credentials: 'include', headers: wsH()});
  if (r.status !== 200) throw new Error('Warta: stan strony HTTP ' + r.status + ' (' + location.href.slice(0, 120) + ')');
  return (await r.json()).state[VW];
};
window.wsAct = async (log, action, data) => {
  const r = await fetch(wsBase() + '/action/variants/VIEW?aid=' + __wcfg.aid, {method: 'POST', credentials: 'include', headers: wsH(),
    body: JSON.stringify({widgetAction: {widgetIdentifier: VW, action, data: JSON.stringify(data)}, approvalFieldAction: null})});
  const t = await r.text();
  if (r.status !== 200) throw new Error('Warta: ' + action + ' ' + JSON.stringify(data).slice(0, 120) + ' → HTTP ' + r.status + ': ' + t.slice(0, 200));
  const d = JSON.parse(t);
  const msgs = d.messages || [];
  const errs = msgs.filter(m => /ERROR/i.test(m.type || ''));
  log.push(action + ' ' + JSON.stringify(data).slice(0, 140) + ' → 200' + (msgs.length ? ' · ' + msgs.map(m => m.type + ': ' + m.message).join(' | ') : ''));
  // 2.47.2: stary szablon dokleja „ERROR Niepoprawna wartość” do KAŻDEJ odpowiedzi (też gdy zmianę przyjmuje — 2.46.8 widział
  // nasze sumy w odpowiedzi), więc ERROR nie zatrzymuje liczenia. Do dziennika pełny komunikat (którego pola dotyczy);
  // o składce decyduje końcowa kontrola stanu z serwera.
  for (const m of errs) log.push('⚠ ERROR po ' + action + ': ' + JSON.stringify(m).slice(0, 400));
  if (!d.state || !d.state[VW]) throw new Error('Warta: ' + action + ' — odpowiedź bez stanu porównywarki');
  return d.state[VW];
};
const wsChosen = w => w.variants.find(v => v.chosen) || w.variants[w.variants.length - 1];
// want = {years, risks: {ZU, PZR_PLUS_UNI, NW1, NW}, keepGroups: ['HOSPITAL_STAY'] gdy szpital w analizie}
window.wsConfigure = async want => {
  const log = [];
  let w = await wsState();
  // 2.47.1: w starszych szablonach stan podaje index = id (dziennik 17.12: {"id":3675800448,"label":"1","index":3675800448}
  // → „Niepoprawna wartość”); Warta chce numeru kolumny od 1 — biorę go z etykiety albo z pozycji. Gdy usunięcie i tak się nie uda,
  // liczę na wariancie wybranym (jego składka jest osobno w stanie), a w dzienniku jest ostrzeżenie.
  let kolumnyOk = true;
  for (let n = 0; n < 5 && w.variants.length > 1; n++) {
    const pos = w.variants.findIndex(v => !v.chosen);
    if (pos < 0) break;
    const extra = w.variants[pos];
    const lab = Number(extra.id.label);
    const idx = Number.isInteger(lab) && lab >= 1 && lab <= w.variants.length + 5 ? lab : pos + 1;
    const przed = w.variants.length;
    try { w = await wsAct(log, 'removeVariant', {id: extra.id.id, label: String(extra.id.label), index: idx}); }
    catch (e) { log.push('⚠ nie usunąłem wariantu ' + extra.id.id + ' (' + String(e.message || e).slice(0, 160) + ') — liczę na wariancie wybranym');
                kolumnyOk = false; w = await wsState(); break; }
    if (w.variants.length >= przed) { log.push('⚠ nie usunąłem wariantu ' + extra.id.id + ' (Warta go zostawiła) — liczę na wariancie wybranym');
                                      kolumnyOk = false; break; }
  }
  let v = wsChosen(w);
  const vid = v.id.id;
  if (want.years && v.insurancePeriodLength !== want.years) {
    const okresy = ((v.availableInsuranceDuration || {}).periods || []).map(p => p.code);
    if (!okresy.includes(want.years)) throw new Error('Warta: okres ' + want.years + ' lat niedostępny (są: ' + okresy.join(', ') + ')');
    const name = (w.availableVariants || []).find(a => a.code === v.variantCode);
    w = await wsAct(log, 'saveVariantHeader', {id: vid, variantCode: v.variantCode, variantName: (name && name.name) || 'Standard',
                                               insurancePeriodLength: want.years});
    v = wsChosen(w);
  }
  for (const g of (w.riskGroups || []).filter(g => g.riskGroupType)) {
    const vg = (g.variantRiskGroups || []).find(x => x.variantId === vid);
    if (vg && vg.chosen && !(want.keepGroups || []).includes(g.code))
      w = await wsAct(log, 'saveRiskGroup', {variantId: vid, riskGroupCode: g.code, riskGroupChosen: false, riskGroupValue: vg.value,
                                             riskGroupType: g.riskGroupType});
  }
  v = wsChosen(w);
  const groupOf = {}, range = {};
  for (const g of w.riskGroups || []) for (const r of g.risks || []) { groupOf[r.code] = g; range[r.code] = r.insuranceSumRange; }
  for (const [k, r] of Object.entries(v.variantRisks))
    if (r.chosen && !r.obligatory && !(k in want.risks) && !(groupOf[k] && groupOf[k].riskGroupType))
      w = await wsAct(log, 'saveRisk', {variantId: vid, riskCode: k, chosen: false, insuranceSum: String(r.insuranceSum || '')});
  for (const [k, sum] of Object.entries(want.risks)) {
    const rg = range[k];
    if (!(k in wsChosen(w).variantRisks)) throw new Error('Warta: w wariancie nie ma ryzyka ' + k);
    if (rg && rg.min != null && (sum < rg.min || (rg.max != null && sum > rg.max)))
      throw new Error('Warta: ' + k + ' = ' + sum + ' poza zakresem ' + rg.min + '–' + rg.max);
    w = await wsAct(log, 'saveRisk', {variantId: vid, riskCode: k, chosen: true, insuranceSum: String(sum)});
  }
  w = await wsState();
  v = wsChosen(w);
  const bad = [];
  for (const [k, sum] of Object.entries(want.risks)) {
    const r = v.variantRisks[k];
    if (!r || !r.chosen) bad.push(k + ': wyłączone');
    else if (Number(r.insuranceSum) !== Number(sum)) bad.push(k + ': jest ' + r.insuranceSum + ', miało być ' + sum);
  }
  if (want.years && v.insurancePeriodLength !== want.years) bad.push('okres: jest ' + v.insurancePeriodLength + ', miało być ' + want.years);
  if (w.variants.length !== 1 && kolumnyOk) bad.push('kolumn: ' + w.variants.length);
  if (!(Number(v.aggregatedPremium) > 0)) bad.push('brak składki wariantu w stanie Warty (' + v.aggregatedPremium + ')');
  return {ok: !bad.length, bad, vid, okres: v.insurancePeriodLength, czestotliwosc: w.paymentFrequencyCode, skladka: v.aggregatedPremium,
          wlaczone: Object.entries(v.variantRisks).filter(([k, r]) => r.chosen).map(([k, r]) => k + '=' + r.insuranceSum), log};
};
