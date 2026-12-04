// LEADENHALL LIS — Ubezpieczenie od Utraty Dochodu (ścieżka MF-PA-NG-Q). Na podstawie skryptu Andrzeja (leadenhall.js).
// Data urodzenia MUSI iść jako dd-mm-rrrr. Odpowiedź zawiera wszystkie oferty z sesji — bierzemy tylko nowe.
// totalPremium jest ROCZNA (z opłatą dystrybucyjną); miesięczna = roczna / 12. PDF oferty robi człowiek w UI.
const LH_BASE = {CITIZENSHIP: 'POLAND', CLAUSE_PERMANENT_INJURIES_PATH: 'RESIGN', CLAUSE_BURNS_PATH: 'RESIGN', CLAUSE_BROKEN_BONES_PATH: 'RESIGN',
  CLAUSE_DEATH_AND_DISMEMBERMENT: false, CLAUSE_INABILITY_TEMP: true, CLAUSE_INABILITY_PERM: true, CLAUSE_INABILITY_PERM_SICKNESS: true,
  CLAUSE_INABILITY_TEMP_SICKNESS: true, CLAUSE_INABILITY_CONDITIONAL_WAITING_PERIOD: false};
window.__seen = window.__seen || new Set();
// p = {dob:'01-01-1975', job:'FITTER', cls:'KLASA_3', ttd:3000, ptd:100000, wait:'_30_DAYS', comp:'_24_MONTHS', inst:'_12'}
window.lhq = async p => {
  const b = {...LH_BASE, INSURED_DOB: p.dob, JOB_TITLE: p.job, JOB_DUTIES_CLASS: p.cls, CLAUSE_INABILITY_TEMP_SUM: p.ttd,
    CLAUSE_INABILITY_PERM: !!p.ptd, CLAUSE_INABILITY_PERM_SUM: p.ptd || 0, CLAUSE_INABILITY_WAITING_PERIOD_ACCIDENT: p.wait || '_30_DAYS',
    CLAUSE_INABILITY_WAITING_PERIOD_DISEASE: p.wait || '_30_DAYS', CLAUSE_INABILITY_COMPENSATION_PERIOD: p.comp || '_24_MONTHS', INSTALLMENTS_COUNT: p.inst || '_12'};
  const r = await fetch('q/quote/MF-PA-NG-Q/quoteWithoutClearing?withMultiplication=true&idPath=MF-PA-NG-Q&mode=newQuoteResetStorage',
    {method: 'POST', credentials: 'include', headers: {'Content-Type': 'application/json', 'Accept': 'application/json'}, body: JSON.stringify(b)});
  const t = await r.text(); let j; try { j = JSON.parse(t) } catch (e) { throw new Error('Leadenhall: odpowiedź ' + r.status + ': ' + t.slice(0, 200)) }
  if (!Array.isArray(j)) throw new Error('Leadenhall: ' + t.slice(0, 200));
  const nw = j.filter(o => !__seen.has(o.productOfferKey)); nw.forEach(o => __seen.add(o.productOfferKey));
  return nw.map(o => { const ri = o.riskInfo || {};
    const tag = ri.AD && +ri.AD.premium > 0 ? 'NNW' : (ri.PTD && +ri.PTD.limit !== p.ptd ? 'PTD' : 'BAZA');
    return {wariant: tag, rocznie: +(+o.totalPremium).toFixed(2), miesiecznie: +((+o.totalPremium) / 12).toFixed(2)}; });
};
