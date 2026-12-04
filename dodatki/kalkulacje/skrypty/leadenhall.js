// LEADENHALL LIS — SquareLife (LH-LI-SQUARELIFE-Q): terminowe ubezpieczenie na życie (od śmierci). Sebastian 2.45.
// Z nagrań Andrzeja (zbadaj.py, 04.12.2026):
//   POST /iau_live/bts/q/quote/LH-LI-SQUARELIFE-Q/init   — ustawia stan kalkulacji (bez tego ERR1025 „No 'quotationState' is set”)
//   POST /iau_live/bts/q/quote/LH-LI-SQUARELIFE-Q/quote  — tylko liczy; pola jako tekst JSON: napisy w cudzysłowach
//        ("\"DORADCA_ROLNICZY\"", "\"dd-mm-rrrr\""), liczby i true bez cudzysłowów
//   odpowiedź: [{monthlyTotalPremium: "53.90" (z opłatą), monthlyPremium, totalPremium (za CAŁY okres), limit, duration,
//                quotationErrors: [{message: "MINIMUM_PREMIUM_REQUIREMENT"}] | null, limitOptions, durationOptions, riskInfo}]
// NIE woła „quote-and-create-offer” (to zakłada ofertę w systemie) — tylko liczy.
window.__lh = window.__lh || {mode: 'newQuoteResetStorage', base: '/iau_live/bts/q/'};
const LHP = () => 'idPath=LH-LI-SQUARELIFE-Q&mode=' + encodeURIComponent(__lh.mode);
const LHH = {'Content-Type': 'application/json', 'Accept': 'application/json, text/plain, */*'};
const lhEnc = o => Object.fromEntries(Object.entries(o).map(([k, v]) =>
  [k, (typeof v === 'number' || typeof v === 'boolean' || /^(\d+|true|false)$/.test(String(v))) ? String(v) : JSON.stringify(String(v))]));
window.lhinit = async () => {
  const r = await fetch(__lh.base + 'quote/LH-LI-SQUARELIFE-Q/init?' + LHP(), {method: 'POST', credentials: 'include', headers: LHH, body: '{}'});
  return r.status;
};
// Lista zawodów: types.json → JOB_LIST [{key: "OFICER_SIL_ZBROJNYCH", label: {pl: "Oficer sił zbrojnych"}}, …]
window.lhjobs = async () => {
  const r = await fetch(__lh.base + 'resource/LH-LI-SQUARELIFE-Q/js/types.json?' + LHP(), {credentials: 'include'});
  return (await r.text()).slice(0, 600000);
};
// p = {dob: 'dd-mm-rrrr', job: 'PRACOWNIK_BIUROWY', sum: 300000, years: 25, adb: 'NOT_SELECTED', tpdb: 'NOT_SELECTED'}
window.lhlife = async p => {
  const body = JSON.stringify(lhEnc({INSURED_PERSONAL_NUMBER_NONE: true, JOB_TITLE: p.job, INSURED_DOB: p.dob, POLICY_LIMIT: Math.round(p.sum),
    INSURANCE_PERIOD: Math.round(p.years), ADB_RIDER: p.adb || 'NOT_SELECTED', TPDB_RIDER: p.tpdb || 'NOT_SELECTED'}));
  const ask = async () => { const r = await fetch(__lh.base + 'quote/LH-LI-SQUARELIFE-Q/quote?' + LHP(),
    {method: 'POST', credentials: 'include', headers: LHH, body}); return [r.status, await r.text()]; };
  if (!__lh.ready) { __lh.init = await lhinit(); __lh.ready = true; }          // jak formularz: najpierw init (2.45.1)
  let [st, t] = await ask();
  const bad = x => /quotationState|ERR1025/.test(x) || /^\s*\[\s*\]\s*$/.test(x) || !x.trim();
  if (bad(t)) { __lh.init = await lhinit(); await new Promise(r => setTimeout(r, 800)); [st, t] = await ask(); }
  let j; try { j = JSON.parse(t) } catch (e) { throw new Error('Leadenhall (życie): odpowiedź ' + st + ': ' + t.slice(0, 300)) }
  if (j && j.errorCode) throw new Error('Leadenhall (życie): ' + t.slice(0, 300));
  const o = Array.isArray(j) ? (j.find(x => /square/i.test(x.productLabel || '')) || j[0]) : j;
  if (!o) throw new Error('Leadenhall (życie): pusta odpowiedź (init ' + __lh.init + ', status ' + st + ', strona ' + location.pathname +
    ') — wysłane: ' + body.replace(/\d{2}-\d{2}-\d{4}/, 'dd-mm-rrrr') + ' — odpowiedź: ' + t.slice(0, 200));
  const errs = (o.quotationErrors || []).map(e => e.message || e.type);
  return {mies: +(o.monthlyTotalPremium || 0), skladka: +(o.monthlyPremium || 0), oplata: +(o.monthlyPolicyFees || 0),
    calosc: +(o.totalPremium || 0), raty: o.installmentsCount || null, limit: +(o.limit || p.sum), okres: o.duration || p.years,
    bledy: errs, sumy: o.limitOptions || [], okresy: o.durationOptions || []};
};
