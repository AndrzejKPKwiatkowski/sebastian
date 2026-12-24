// LEADENHALL LIS — SquareLife (LH-LI-SQUARELIFE-Q): terminowe ubezpieczenie na życie (od śmierci). Sebastian 2.45.2.
// Z nagrań Andrzeja (zbadaj.py v3, 04.12.2026) — dokładnie jak formularz:
//   POST …/quote/LH-LI-SQUARELIFE-Q/init (bez treści) → {idQs: "585f…"}; ten idQs idzie potem w nagłówku „x-eis-id-qs”
//        (bez niego portal odpowiada pustą listą []).
//   POST …/quote/LH-LI-SQUARELIFE-Q/quote — pola jako tekst JSON: JOB_TITLE "\"KOD\"", INSURED_DOB "\"1989-05-12\"" (rrrr-mm-dd),
//        POLICY_LIMIT "{\"value\":500000,\"currencyType\":\"PLN\"}", INSURANCE_PERIOD "20", ADB/TPDB_RIDER "\"NOT_SELECTED\"".
//   odpowiedź: [{monthlyTotalPremium: "111.10" (z opłatą), monthlyPremium, totalPremium (za CAŁY okres), limit, duration,
//                quotationErrors: [{message: "MINIMUM_PREMIUM_REQUIREMENT"}] | null, limitOptions, durationOptions}]
// NIE woła „quote-and-create-offer” (to zakłada ofertę w systemie) — tylko liczy.
window.__lh = window.__lh || {mode: 'newQuoteResetStorage', base: '/iau_live/bts/q/', qs: ''};
const LHP = () => 'idPath=LH-LI-SQUARELIFE-Q&mode=' + encodeURIComponent(__lh.mode);
const LHH = () => Object.assign({'Content-Type': 'application/json;charset=UTF-8', 'Accept': 'application/json, text/plain, */*'},
  __lh.qs ? {'x-eis-id-qs': __lh.qs} : {});
window.lhinit = async () => {
  const r = await fetch(__lh.base + 'quote/LH-LI-SQUARELIFE-Q/init?' + LHP(),
    {method: 'POST', credentials: 'include', headers: {'Accept': 'application/json, text/plain, */*'}});
  const t = await r.text(); let j = {}; try { j = JSON.parse(t) } catch (e) {}
  __lh.qs = j.idQs || '';
  if (!__lh.qs) throw new Error('Leadenhall: init nie zwrócił idQs (status ' + r.status + '): ' + t.slice(0, 200));
  return r.status;
};
// Lista zawodów: types.json → JOB_LIST [{key: "OFICER_SIL_ZBROJNYCH", label: {pl: "Oficer sił zbrojnych"}}, …]
window.lhjobs = async () => {
  const r = await fetch(__lh.base + 'resource/LH-LI-SQUARELIFE-Q/js/types.json?' + LHP(), {credentials: 'include'});
  return (await r.text()).slice(0, 600000);
};
// p = {dob: 'rrrr-mm-dd', job: 'PRACOWNIK_BIUROWY', sum: 500000, years: 20, adb: 'NOT_SELECTED', tpdb: 'NOT_SELECTED'}
window.lhlife = async p => {
  const q = v => JSON.stringify(String(v));
  const body = JSON.stringify({INSURED_PERSONAL_NUMBER_NONE: 'true', JOB_TITLE: q(p.job), INSURED_DOB: q(p.dob),
    POLICY_LIMIT: JSON.stringify({value: Math.round(p.sum), currencyType: 'PLN'}), INSURANCE_PERIOD: String(Math.round(p.years)),
    ADB_RIDER: q(p.adb || 'NOT_SELECTED'), TPDB_RIDER: q(p.tpdb || 'NOT_SELECTED')});
  const ask = async () => { const r = await fetch(__lh.base + 'quote/LH-LI-SQUARELIFE-Q/quote?' + LHP(),
    {method: 'POST', credentials: 'include', headers: LHH(), body}); return [r.status, await r.text()]; };
  if (!__lh.ready) { __lh.init = await lhinit(); __lh.ready = true; }          // jak formularz: najpierw init (2.45.1)
  let [st, t] = await ask();
  const bad = x => /quotationState|ERR1025/.test(x) || /^\s*\[\s*\]\s*$/.test(x) || !x.trim();
  if (bad(t)) { __lh.init = await lhinit(); await new Promise(r => setTimeout(r, 800)); [st, t] = await ask(); }
  let j; try { j = JSON.parse(t) } catch (e) { throw new Error('Leadenhall (życie): odpowiedź ' + st + ': ' + t.slice(0, 300)) }
  if (j && j.errorCode) throw new Error('Leadenhall (życie): ' + t.slice(0, 300));
  const o = Array.isArray(j) ? (j.find(x => /square/i.test(x.productLabel || '')) || j[0]) : j;
  if (!o) throw new Error('Leadenhall (życie): pusta odpowiedź (init ' + __lh.init + ', status ' + st + ', strona ' + location.pathname +
    ') — wysłane: ' + body.replace(/\d{4}-\d{2}-\d{2}/, 'rrrr-mm-dd') + ' — odpowiedź: ' + t.slice(0, 200));
  const errs = (o.quotationErrors || []).map(e => e.message || e.type);
  return {mies: +(o.monthlyTotalPremium || 0), skladka: +(o.monthlyPremium || 0), oplata: +(o.monthlyPolicyFees || 0),
    calosc: +(o.totalPremium || 0), raty: o.installmentsCount || null, limit: +(o.limit || p.sum), okres: o.duration || p.years,
    bledy: errs, sumy: o.limitOptions || [], okresy: o.durationOptions || []};
};

// ───────────── L4 — Leadenhall „Ochrona przychodu” (MF-PA-NG-Q): okresowa (TTD) i trwała (PTD) niezdolność do pracy ─────────────
// Sebastian 2.56.0, z nagrania Agi (24.12.2026). Tak jak formularz portalu:
//   POST …/quote/MF-PA-NG-Q/init → {idQs} (nagłówek x-eis-id-qs),
//   POST …/quote/remote-value/<nazwa> z odpowiedziami → {result} (dozwolone okresy wyczekiwania / odszkodowawcze),
//   POST …/quote/MF-PA-NG-Q/quoteWithoutClearing?withMultiplication=true z odpowiedziami → lista wariantów
//        [{premium, policyFees, totalPremium (rocznie), riskInfo: {TTD, TTD_S, PTD, PTD_S, D, AD…}, additionalMessages}].
// Odpowiedzi to zwykłe wartości (bez dodatkowego cudzysłowu), np. INSURED_DOB "28-07-2003", JOB_TITLE "ELECTRICIAN".
// NIE woła „create-offers” (to zakłada ofertę w systemie Leadenhall) — tylko liczy.
window.__l4 = window.__l4 || {qs: ''};
const L4Q = 'idPath=MF-PA-NG-Q&mode=newQuoteResetStorage';
const L4H = () => Object.assign({'Content-Type': 'application/json;charset=UTF-8', 'Accept': 'application/json, text/plain, */*'},
  __l4.qs ? {'x-eis-id-qs': __l4.qs} : {});
window.l4init = async () => {
  const r = await fetch(__lh.base + 'quote/MF-PA-NG-Q/init?' + L4Q,
    {method: 'POST', credentials: 'include', headers: {'Accept': 'application/json, text/plain, */*'}});
  const t = await r.text(); let j = {}; try { j = JSON.parse(t) } catch (e) {}
  __l4.qs = j.idQs || '';
  if (!__l4.qs) throw new Error('Leadenhall L4: init nie zwrócił idQs (status ' + r.status + '): ' + t.slice(0, 200));
  __l4.ready = true;
  return r.status;
};
// Zawody i klasy: types.json → [{key, pl, minA, minS}], klasy [{key, pl}]
window.l4jobs = async () => {
  const r = await fetch(__lh.base + 'resource/MF-PA-NG-Q/js/types.json?' + L4Q, {credentials: 'include'});
  const j = JSON.parse(await r.text());
  return {zawody: (j.JOB_LIST || []).map(x => ({key: x.key, pl: (x.label || {}).pl || x.key,
            minA: x.minimumAccidentWaitingPeriod || '', minS: x.minimumSicknessWaitingPeriod || ''})),
          klasy: (j.JOB_DUTIES_CLASS || []).map(x => ({key: x.key, pl: (x.label || {}).pl || x.key}))};
};
const l4post = async (url, a) => {
  if (!__l4.ready) await l4init();
  const go = async () => { const r = await fetch(__lh.base + url, {method: 'POST', credentials: 'include', headers: L4H(), body: JSON.stringify(a)});
    return [r.status, await r.text()]; };
  let [st, t] = await go();
  if (st >= 400 || !t.trim() || /quotationState|ERR1025/.test(t)) { await l4init(); await new Promise(r => setTimeout(r, 600)); [st, t] = await go(); }
  let j; try { j = JSON.parse(t) } catch (e) { throw new Error('Leadenhall L4: odpowiedź ' + st + ': ' + t.slice(0, 300)) }
  if (j && j.errorCode) throw new Error('Leadenhall L4: ' + t.slice(0, 300));
  return j;
};
window.l4value = async (name, a) => ((await l4post('quote/remote-value/' + name + '?' + L4Q, a)) || {}).result;
window.l4quote = async a => {
  const j = await l4post('quote/MF-PA-NG-Q/quoteWithoutClearing?withMultiplication=true&' + L4Q, a);
  return (Array.isArray(j) ? j : [j]).filter(Boolean).map(o => ({
    klucz: o.productOfferKey || '', skladka: +(o.premium || 0), oplata: +(o.policyFees || 0), razem: +(o.totalPremium || 0),
    raty: o.installmentsCount || null, limit: +(o.limit || 0), odmowa: !!o.hasDecline, ocena: !!o.hasReferral,
    bledy: (o.quotationErrors || []).map(e => e.message || e.type || String(e)),
    ryzyka: Object.fromEntries(Object.entries(o.riskInfo || {}).map(([k, v]) => [k, {skladka: +(v.premium || 0), suma: +(v.limit || 0)}])),
    info: o.additionalMessages || {}}));
};
