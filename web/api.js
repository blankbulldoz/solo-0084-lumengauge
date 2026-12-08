export async function request(path, body) {
  const response = await fetch('/api/lumen/' + path, body === undefined ? {} : {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
  });
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || '请求失败');
  return value;
}
export async function readFile(input) {
  const file = input.files[0];
  if (!file) return null;
  try { return JSON.parse(await file.text()); }
  finally { input.value = ''; }
}
export async function readFiles(input) {
  const files = [...input.files];
  input.value = '';
  return Promise.all(files.map(file => file.text().then(text => JSON.parse(text))));
}
