// SPDX-License-Identifier: GPL-2.0-only
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const root = __dirname + '/../files/www/luci-static/resources/view/';
function load(path) {
	const source = fs.readFileSync(root + path, 'utf8');
	const base = { extend: x => x };
	return new Function('view', 'baseclass', 'ui', 'L', 'E', source)(
		base, base, { createHandlerFn: () => null }, { url: path => path }, (...args) => args
	);
}
const page = load('system/er1-firmware.js');
const status = load('status/include/09_er1.js');
const local = 'installed 25.12.2 9\nrepository MechanE/er1-firmware\n';
const render = info => JSON.stringify(page.render({ stdout: local + info }));
const same = 'candidate er1-v25.12.2-r9';
const next = 'candidate er1-v25.12.2-r10';
const other = 'candidate other-v30.12.3-r1\ncandidate er1-v26.12.2-rc1-r1';
assert.match(render(same), /已是最新发布版/);
assert.match(render(next), /有可用更新/);
assert.match(render('upstream 25.12.3'), /上游有新版本/);
assert.match(render(other), /暂未取得项目发布版本/);
assert.match(render(next + '\ncandidate er1-v25.12.10-r1'), /releases\/tag\/er1-v25.12.10-r1/);
assert.equal(status.render(local + same), null);
assert.equal(status.render(local + other), null);
assert.match(JSON.stringify(status.render(local + next)), /25.12.2-r10/);
const releases = 'candidate er1-v25.12.2-r5\ncandidate er1-v25.12.3-r1';
assert.match(render(releases), /releases\/tag\/er1-v25\.12\.3-r1/);
assert.match(JSON.stringify(status.render('installed 25.12.2 5\n' + releases)), /25\.12\.3-r1/);
assert.equal(status.render('installed 25.12.3 1\n' + releases), null);
console.log('LuCI version comparisons passed');
