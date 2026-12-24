'use strict';
'require baseclass';
'require fs';

return baseclass.extend({
	title: '太乙 ER1 固件更新',
	load() {
		return L.resolveDefault(fs.read('/tmp/er1-firmware-status'), '');
	},
	render(text) {
		const installed = /^installed (\d+)\.(\d+)\.(\d+) (\d+)$/m.exec(text);
		if (!installed)
			return null;
		const current = installed.slice(1).map(Number);
		let best = current;
		for (const line of text.split('\n')) {
			const match = /^candidate er1-v(\d+)\.(\d+)\.(\d+)-r(\d+)$/.exec(line);
			if (!match)
				continue;
			const v = match.slice(1).map(Number);
			const i = v.findIndex((n, pos) => n !== best[pos]);
			if (i >= 0 && v[i] > best[i])
				best = v;
		}
		if (best === current)
			return null;
		return E('a', { href: L.url('admin/system/er1-firmware') },
			'发现新固件 ' + best.slice(0, 3).join('.') + '-r' + best[3] + '，查看发布信息');
	}
});
