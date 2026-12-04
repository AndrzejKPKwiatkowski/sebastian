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
  const det = {gtc: 'VNZ-OWU-0625', gtcCode: 'VNZ', gtcType: 'OWU', appendix: 'VNZ-ZAL-0625', appendixCode: 'VNZ', variant: 'VNZ-VAR-0625-1', variantCode: 'VNZ_1',
    wholeLifeVariant: false, sumInsuredTypeCode: 'CONSTANT', sumInsured: p.life, insurancePeriodInYears: p.years};
  const base = {insured: ins, insurer, premiumFrequencyCode: 'MONTHLY', insuredContractForVnzDto: {vnzDetailsDto: det, vnzWholeLifeDto: null, vnzDecreasingSumDto: null},
    calculationType: 'PREMIUM', validationRequestDataDto: {insurancePeriodInYears: p.years}, calculatedPart: 'BASIC', activeInsuredId: id};
  const b1 = await post('VNZ/calculator/calculate', base);
  if (!b1 || !b1.insuredContractForVnzDto) return {err: 'basic', info: String(JSON.stringify(b1)).slice(0, 300)};
  det.premiumAmount = b1.insuredContractForVnzDto.vnzDetailsDto.premiumAmount;
  const riders = (p.riders || []).filter(r => r.sum > 0).map(r => { const f = arr.find(a => a.riderWithVariants.productCode === r.code);
    if (!f) return null; const rw = f.riderWithVariants;
    const v = (rw.variants.find(v => v.rider.variantCode === r.v) || rw.variants[0]).rider; return Object.assign({}, v, {premium: null, sumAssured: r.sum, calculationType: 'PREMIUM'}); }).filter(Boolean);
  const b2 = await post('VNZ/calculator/calculate', Object.assign({}, base, {insuredContractForVnzDto: {vnzDetailsDto: det, vnzWholeLifeDto: null, vnzDecreasingSumDto: null,
    vnzDecreasingSumYearDtoList: null, vnzRiders: riders}, calculatedPart: 'RIDER'}));
  if (!b2 || !b2.insuredContractForVnzDto) return {err: 'rider', info: String(JSON.stringify(b2)).slice(0, 400)};
  const c = b2.insuredContractForVnzDto;
  const total = Math.round((c.vnzDetailsDto.premiumAmount + (c.vnzRiders || []).reduce((s, r) => s + r.premium, 0)) * 100) / 100;
  let docId = null;
  if (fname) { const gen = {insurer, isInsurerSameAsInsured: true, premiumFrequencyCode: 'MONTHLY', insuredMap: {[id]: {participant: ins, insuredContractForVnzDto: c,
    calculationType: 'PREMIUM', validationRequestDataDto: {insurancePeriodInYears: p.years}, validationResponseDataDto: b2.validationResponseDataDto,
    calculatedPart: 'RIDER', isCalculated: true}}, activeInsuredId: id}; docId = await post('documents/VNZ/calculation/generate', gen); }
  return {docId, podstawowa: c.vnzDetailsDto.premiumAmount, dodatki: (c.vnzRiders || []).map(r => ({kod: r.productCode, suma: r.sumAssured, skladka: r.premium})), razem: total};
};
window.vpdf = async docId => {
  const id = (docId && typeof docId === 'object') ? (docId.id || docId.documentId || JSON.stringify(docId)) : docId;
  const r = await fetch(__base + 'api/v2/documents/' + id + '?pdf', {headers: VH(), credentials: 'include'});
  return __pdf(r);
};
