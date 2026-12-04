// Wspólne: blob → base64 (Sebastian zapisuje PDF sam, bez folderu Pobrane).
window.__b64 = async b => {
  const buf = new Uint8Array(await b.arrayBuffer()); let s = '';
  for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
  return btoa(s);
};
window.__pdf = async r => {
  const b = await r.blob(); const ok = r.ok && b.size > 500;
  return {ok, status: r.status, typ: b.type || '', b64: ok ? await __b64(b) : '', tekst: ok ? '' : (await b.text()).slice(0, 300)};
};
