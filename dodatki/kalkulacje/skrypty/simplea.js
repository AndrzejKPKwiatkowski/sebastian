// SIMPLEA — agent.mojasimplea.pl (po zalogowaniu). Przelicza ZAPISANĄ kalkulację-szablon na datę urodzenia klienta.
// Na podstawie skryptu Andrzeja (simplea.js). Szablonu nie nadpisuje: PDF powstaje z przeliczonego modelu.
const API = '/api/online-poland/agent-web/';
const SH = () => ({'Content-Type': 'application/json', 'X-Simplea-Auth-Token': localStorage.getItem('token')});
const __nap = ms => new Promise(r => setTimeout(r, ms));
// 2.45: po zalogowaniu portal zapisuje token chwilę później — czekamy na niego (do 15 s), zamiast wołać API bez tokenu
window.stoken = async () => { for (let i = 0; i < 30; i++) { if (localStorage.getItem('token')) return true; await __nap(500); }
  throw new Error('Simplea: po zalogowaniu nie ma tokenu w przeglądarce — zaloguj się w oknie Simplei i spróbuj ponownie.'); };
window.sload = async id => {
  await stoken();
  let last = '';
  for (let a = 0; a < 2; a++) {
    const r = await fetch(API + 'model-data/load', {method: 'POST', headers: SH(), body: JSON.stringify({onlinePolicyExternalId: id})});
    const t = await r.text(); last = r.status + ': ' + t.slice(0, 200);
    let m = null; try { m = JSON.parse(t) } catch (e) {}
    if (m && m.Participants && m.Participants.length && m.InsuredPersons && m.InsuredPersons.length) return m;
    await __nap(2500);
  }
  throw new Error('Simplea: nie wczytałem kalkulacji-szablonu ' + id + ' (sprawdź id w Ustawieniach portali) — odpowiedź ' + last);
};
const __sum = (o, d) => { if (!o || typeof o !== 'object' || d > 3) return 0;      // suma ubezpieczenia w grupie (best effort)
  for (const [k, v] of Object.entries(o)) { if (/premium/i.test(k)) continue;
    if (/(sum|amount|limit|benefit)/i.test(k) && typeof v === 'number' && v >= 1000) return v;
    const r = __sum(v, d + 1); if (r) return r; } return 0; };
window.ssum = m => { const rows = []; let tot = 0;
  m.InsuredPersons[0].SuggestedInsurance.ProtectionGroups.forEach(x => { const f = x.PremiumChosenTotal && x.PremiumChosenTotal.Frequency;
    if (f > 0) { tot += f; rows.push({kod: x.RiderCategoryCode, skladka: f, suma: __sum(x, 0)}) } });
  return {razem: +tot.toFixed(2), wiersze: rows}; };   // FAM_1DTH=życie, FAM_1ACC=uszczerbek NW, FAM_1ASSIST=assistance
window.scalc = async (id, dob, age) => {
  const m = await sload(id); const c = JSON.parse(JSON.stringify(m)); const idn = c.Participants[0].Identification;
  idn.BirthDt = dob; idn.CurrentAge = age;
  const r = await fetch(API + 'calculations/recalculate', {method: 'POST', headers: SH(), body: JSON.stringify({jsonOnlineModel: JSON.stringify(c)})});
  const t = await r.text(); let n; try { n = JSON.parse(t) } catch (e) { throw new Error('Simplea: przeliczenie nie wyszło: ' + t.slice(0, 200)) }
  if (!n.Participants || !n.InsuredPersons) throw new Error('Simplea: przeliczenie zwróciło coś innego niż kalkulację: ' + t.slice(0, 200));
  window.__last = n; return {wiek: n.Participants[0].Identification.CurrentAge, ...ssum(n)};
};
window.spdf = async () => {
  const r = await fetch(API + 'documents/get-illustration-document', {method: 'POST', headers: SH(), body: JSON.stringify({jsonOnlineModel: JSON.stringify(__last)})});
  return __pdf(r);
};
