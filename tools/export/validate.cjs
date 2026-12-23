// Khronos glTF validator on a .glb: node tools/export/validate.cjs FILE.glb [report.json]
// Needs the npm package gltf-validator (tools/export/export.sh installs it into build/export/.validator).
const fs = require('fs');
const path = require('path');
const root = path.resolve(__dirname, '..', '..');
let validator;
try { validator = require(path.join(root, 'build', 'export', '.validator', 'node_modules', 'gltf-validator')); }
catch (e) { validator = require('gltf-validator'); }
(async () => {
  const p = process.argv[2];
  const r = await validator.validateBytes(new Uint8Array(fs.readFileSync(p)), {maxIssues: 1000});
  const i = r.issues;
  const counts = {};
  for (const m of i.messages) { const k = ['error', 'warning', 'info', 'hint'][m.severity] + ' ' + m.code; counts[k] = (counts[k] || 0) + 1; }
  console.log(`glTF validator ${r.validatorVersion}: ${i.numErrors} errors, ${i.numWarnings} warnings, ${i.numInfos} infos, ${i.numHints} hints`);
  for (const [k, v] of Object.entries(counts)) console.log(`  ${v} x ${k}`);
  for (const m of i.messages.filter(m => m.severity <= 1).slice(0, 20)) console.log('  ', m.code, m.message, m.pointer);
  if (process.argv[3]) fs.writeFileSync(process.argv[3], JSON.stringify({issues: {numErrors: i.numErrors, numWarnings: i.numWarnings, numInfos: i.numInfos, numHints: i.numHints, counts}, info: r.info}, null, 1));
  process.exit(i.numErrors ? 1 : 0);
})();
