import { JSDOM } from 'jsdom';
import fs from 'fs';
const dom = new JSDOM('<!doctype html><body></body>', { pretendToBeVisual: true });
globalThis.window = dom.window; globalThis.document = dom.window.document;
Object.defineProperty(globalThis,'navigator',{value:dom.window.navigator,configurable:true});
const mermaid = (await import('mermaid')).default;
mermaid.initialize({ startOnLoad: false });
const t = fs.readFileSync(process.argv[2], 'utf8');
const blocks = [...t.matchAll(/```mermaid\n([\s\S]*?)```/g)].map(m => m[1]);
let bad = 0;
for (const [i, b] of blocks.entries()) {
  try { const r = await mermaid.parse(b); console.log('block', i, b.split('\n')[0].trim(), 'PARSE OK'); }
  catch (e) { bad++; console.log('block', i, 'ERROR', String(e.message || e).slice(0, 400)); }
}
// negative control: the parser must reject a broken diagram, or a pass above means nothing
try { await mermaid.parse('sequenceDiagram\n  A->>'); console.log('negative control: NOT rejected (check is meaningless)'); }
catch (e) { console.log('negative control: rejected as expected'); }
console.log('blocks', blocks.length, 'failures', bad);
