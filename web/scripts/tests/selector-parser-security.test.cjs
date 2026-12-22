const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { createRequire } = require('node:module');
const { test } = require('node:test');
const typographyRequire = createRequire(require.resolve('@tailwindcss/typography'));

test('typography selector parsing handles adversarial selectors within bounded time', () => {
  const result = spawnSync(process.execPath, ['-e', `
    const assert = require('node:assert/strict');
    const parser = require(${JSON.stringify(typographyRequire.resolve('postcss-selector-parser'))});
    const normal = '.prose :where(a):not(:where([class~="not-prose"] *))';
    assert.equal(parser().processSync(normal), normal);
    for (const selector of [
      '1'.repeat(40000) + '.a'.repeat(40000),
      '/**/ '.repeat(40000),
      '.a' + '( )'.repeat(16000),
      String.fromCharCode(92).repeat(16000) + '|a',
    ]) assert.ok(parser().astSync(selector));
  `], {encoding: 'utf8', timeout: 5000});
  assert.ifError(result.error);
  assert.equal(result.status, 0, result.stderr);
});
