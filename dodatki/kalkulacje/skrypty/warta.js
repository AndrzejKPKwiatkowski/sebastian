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
  return [...t.rows].find(r => r.cells.length === 3 && r.cells[0].innerText.split('\n')[0].trim() === l); };
const need = l => { const r = rowOf(l); if (!r) throw new Error('Warta: nie widzę wiersza „' + l + '” — czy otwarta jest strona Konfiguracja wariantu?'); return r; };
window.wsetR = async (l, v) => { const c = need(l).cells[2]; const e = c.querySelector('select') || c.querySelector('input[type=text]');
  if (e.tagName === 'SELECT') { e.value = v; e.dispatchEvent(new Event('change', {bubbles: true})); }
  else { e.focus(); e.value = v; ['input', 'change', 'blur'].forEach(x => e.dispatchEvent(new Event(x, {bubbles: true}))); }
  await sleep(__wcfg.wait || 3500); };
window.wcheck = l => [...need(l).querySelectorAll('checkbox input')].map(i => i.checked);
window.wtoggle = async (l, col) => { need(l).querySelectorAll('checkbox label.checkradio-label')[col].click(); await sleep(__wcfg.wait || 3500); };
window.wtot = () => { const t = document.body.innerText; const i = t.indexOf('Porównywarka Wariantów'); return i < 0 ? '' : t.slice(i + 22, i + 140).replace(/\s+/g, ' '); };
window.rowsInfo = () => { const t = wtable(); if (!t) return [];
  return [...t.rows].filter(r => r.cells.length === 3).map(r => { const c = r.cells[2]; const i = c.querySelector('input[type=text],select');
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
const wlabels = () => { const t = wtable(); return t ? [...t.rows].filter(r => r.cells.length === 3).map(r => r.cells[0].innerText.split('\n')[0].trim()) : []; };
window.wconf = async c => {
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
window.wpdf = async () => {
  const r = await fetch('/life/api/rest/print/' + __wcfg.calc + '/calculation/PDF?aid=' + __wcfg.aid, {credentials: 'include',
    headers: {'Accept': 'application/pdf, */*', 'X-XSRF-TOKEN': WH()['X-XSRF-TOKEN']}});
  return __pdf(r);
};
