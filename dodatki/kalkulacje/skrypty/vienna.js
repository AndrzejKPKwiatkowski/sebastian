// VIENNA LIFE Salsa — Vie na Życie (VNZ). Strona https://salsa.viennalife.pl/salsa/calculation
// Na podstawie skryptu Andrzeja (vienna.js). Tylko liczy i generuje dokument kalkulacji.
window.__base = '/salsa/';
const vck = () => Object.fromEntries(document.cookie.split(';').map(c => c.trim().split('=')));
const VH = () => ({'X-XSRF-TOKEN': decodeURIComponent(vck()['XSRF-TOKEN'] || ''), 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json, text/plain, */*'});
// p = {dob:'1975-01-01', prof, fn, ln, life, years, riders:[{code:'PZ',v:'PZ_2',sum},{code:'TUNW',sum},{code:'SZP',sum}]}
window.vcalc = async function (p, fname) {
  const H = Object.assign({'Content-Type': 'application/json'}, VH()); const B = __base + 'api/v2/';
  const id = 796310920238449000 + Math.floor(Math.random() * 1000);
  const ins = {id, legalFormCode: 'NATURAL_PERSON', birthDate: p.dob + 'T00:00:00.000Z', profession: p.prof, firstName: p.fn, lastName: p.ln, roleCodes: ['INSURED', 'INSURER']};
  const insurer = {id, birthDate: p.dob + 'T00:00:00.000Z', legalFormCode: 'NATURAL_PERSON'};
  const post = async (u, b) => { const r = await fetch(B + u, {method: 'POST', headers: H, body: JSON.stringify(b), credentials: 'include'}); const t = await r.text(); try { return JSON.parse(t) } catch (e) { return t } };
  const setup = await post('calculator/rider-setup', {insurer, insured: {id, birthDate: ins.birthDate, roleCodes: ['INSURED', 'INSURER']}, basicProductCode: 'VNZ'});
  if (!setup || !setup.participantsConfigMap) return {err: 'setup', info: String(JSON.stringify(setup)).slice(0, 300)};
  const arr = Object.values(setup.participantsConfigMap)[0];
  const katalog = vkat(arr);
  const det = {gtc: 'VNZ-OWU-0625', gtcCode: 'VNZ', gtcType: 'OWU', appendix: 'VNZ-ZAL-0625', appendixCode: 'VNZ', variant: 'VNZ-VAR-0625-1', variantCode: 'VNZ_1',
    wholeLifeVariant: false, sumInsuredTypeCode: 'CONSTANT', sumInsured: p.life, insurancePeriodInYears: p.years};
  const base = {insured: ins, insurer, premiumFrequencyCode: 'MONTHLY', insuredContractForVnzDto: {vnzDetailsDto: det, vnzWholeLifeDto: null, vnzDecreasingSumDto: null},
    calculationType: 'PREMIUM', validationRequestDataDto: {insurancePeriodInYears: p.years}, calculatedPart: 'BASIC', activeInsuredId: id};
  const b1 = await post('VNZ/calculator/calculate', base);
  if (!b1 || !b1.insuredContractForVnzDto) return {err: 'basic', info: String(JSON.stringify(b1)).slice(0, 300)};
  det.premiumAmount = b1.insuredContractForVnzDto.vnzDetailsDto.premiumAmount;
  // 2.59: brak umowy albo nieznany wariant = wyraźny błąd (wcześniej: umowa po cichu pomijana, wariant zamieniany na pierwszy z listy)
  const riders = [];
  for (const r of (p.riders || []).filter(r => r.sum > 0)) {
    const f = arr.find(a => a.riderWithVariants.productCode === r.code);
    if (!f) return {err: 'brak-umowy', info: 'Vienna nie ma umowy dodatkowej ' + r.code + ' dla tej osoby. Dostępne: ' + katalog.map(k => k.kod).join(', '), katalog};
    const vs = f.riderWithVariants.variants || [];
    let v = r.v ? vs.find(x => x.rider.variantCode === r.v) : (vs.length === 1 ? vs[0] : null);
    if (!v) return {err: 'wariant', info: 'Umowa ' + r.code + ': ' + (r.v ? 'nie ma wariantu ' + r.v : 'kilka wariantów — wybierz w Ustawieniach') +
      '. Dostępne: ' + vs.map(x => x.rider.variantCode).join(', '), katalog};
    riders.push(Object.assign({}, v.rider, {premium: null, sumAssured: r.sum, calculationType: 'PREMIUM'}));
  }
  const b2 = await post('VNZ/calculator/calculate', Object.assign({}, base, {insuredContractForVnzDto: {vnzDetailsDto: det, vnzWholeLifeDto: null, vnzDecreasingSumDto: null,
    vnzDecreasingSumYearDtoList: null, vnzRiders: riders}, calculatedPart: 'RIDER'}));
  if (!b2 || !b2.insuredContractForVnzDto) return {err: 'rider', info: String(JSON.stringify(b2)).slice(0, 400)};
  const c = b2.insuredContractForVnzDto;
  const got = c.vnzRiders || [];
  const miss = riders.filter(r => !got.some(g => g.productCode === r.productCode && typeof g.premium === 'number'));
  if (miss.length) return {err: 'odrzucona', info: 'Vienna nie policzyła umów: ' + miss.map(r => r.productCode + '/' + r.variantCode).join(', ') +
    ' — składka bez nich byłaby myląca. Odpowiedź: ' + String(JSON.stringify(b2.validationResponseDataDto || b2)).slice(0, 300), katalog};
  const total = Math.round((c.vnzDetailsDto.premiumAmount + (c.vnzRiders || []).reduce((s, r) => s + r.premium, 0)) * 100) / 100;
  let docId = null;
  if (fname) { const gen = {insurer, isInsurerSameAsInsured: true, premiumFrequencyCode: 'MONTHLY', insuredMap: {[id]: {participant: ins, insuredContractForVnzDto: c,
    calculationType: 'PREMIUM', validationRequestDataDto: {insurancePeriodInYears: p.years}, validationResponseDataDto: b2.validationResponseDataDto,
    calculatedPart: 'RIDER', isCalculated: true}}, activeInsuredId: id}; docId = await post('documents/VNZ/calculation/generate', gen); }
  return {docId, podstawowa: c.vnzDetailsDto.premiumAmount, katalog,
    dodatki: got.map(r => ({kod: r.productCode, wariant: r.variantCode || '', nazwa: vnames(r).join(' / '), suma: r.sumAssured, skladka: r.premium})), razem: total};
};
// 2.59: katalog umów dodatkowych z rider-setup — kody, nazwy, warianty i limity sum (do dziennika i do potwierdzenia kodu NZ)
const vnames = o => { const out = []; for (const [k, v] of Object.entries(o || {})) {
  if (typeof v === 'string' && /name|label|desc|title/i.test(k) && v.length < 160) out.push(v);
  else if (v && typeof v === 'object' && !Array.isArray(v) && /name|label|desc|title/i.test(k)) for (const x of Object.values(v)) if (typeof x === 'string' && x.length < 160) out.push(x); }
  return [...new Set(out)]; };
const vlims = o => { const out = {}; const walk = (x, d) => { if (!x || typeof x !== 'object' || d > 2) return;
  for (const [k, v] of Object.entries(x)) { if (typeof v === 'number' && /min|max|limit/i.test(k)) out[k] = v; else if (v && typeof v === 'object' && !Array.isArray(v)) walk(v, d + 1); } };
  walk(o, 0); return out; };
window.vkat = arr => (arr || []).map(a => { const rw = a.riderWithVariants || {}; return {kod: rw.productCode, nazwa: vnames(rw).concat(vnames(a)).join(' / '),
  limity: Object.assign(vlims(a), vlims(rw)), warianty: (rw.variants || []).map(v => ({kod: v.rider.variantCode, nazwa: vnames(v.rider).concat(vnames(v)).join(' / '),
  limity: Object.assign(vlims(v), vlims(v.rider))}))}; });
window.vkatalog = async function (dob) {
  const H = Object.assign({'Content-Type': 'application/json'}, VH());
  const id = 796310920238449000 + Math.floor(Math.random() * 1000), bd = dob + 'T00:00:00.000Z';
  const r = await fetch(__base + 'api/v2/calculator/rider-setup', {method: 'POST', headers: H, credentials: 'include', body: JSON.stringify(
    {insurer: {id, birthDate: bd, legalFormCode: 'NATURAL_PERSON'}, insured: {id, birthDate: bd, roleCodes: ['INSURED', 'INSURER']}, basicProductCode: 'VNZ'})});
  const t = await r.text(); let j; try { j = JSON.parse(t) } catch (e) { return {err: 'setup', info: t.slice(0, 300)} }
  if (!j || !j.participantsConfigMap) return {err: 'setup', info: t.slice(0, 300)};
  return {katalog: vkat(Object.values(j.participantsConfigMap)[0])};
};
window.vpdf = async docId => {
  const id = (docId && typeof docId === 'object') ? (docId.id || docId.documentId || JSON.stringify(docId)) : docId;
  const r = await fetch(__base + 'api/v2/documents/' + id + '?pdf', {headers: VH(), credentials: 'include'});
  return __pdf(r);
};
