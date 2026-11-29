"""Single-file HTML report: findings first, then per-device detail."""
from jinja2 import Environment, select_autoescape

_ENV = Environment(autoescape=select_autoescape(default=True))
_TEMPLATE = _ENV.from_string("""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ title }}</title>
<style>
 body{font:14px/1.45 system-ui,sans-serif;margin:2rem auto;max-width:1100px;padding:0 1rem;color:#1f2328}
 h1{margin-bottom:.2rem} .muted{color:#656d76}
 .badge{display:inline-block;padding:.1rem .55rem;border-radius:1rem;font-weight:600;font-size:12px}
 .CRITICAL{background:#ffebe9;color:#cf222e}.WARNING{background:#fff8c5;color:#9a6700}
 .INFO{background:#ddf4ff;color:#0969da}.OK{background:#dafbe1;color:#1a7f37}
 table{border-collapse:collapse;width:100%;margin:.5rem 0 1.5rem}
 th,td{border:1px solid #d0d7de;padding:4px 8px;text-align:left;vertical-align:top}
 th{background:#f6f8fa} td.up{color:#1a7f37} td.down{color:#cf222e;font-weight:600}
</style></head><body>
<h1>{{ title }}</h1>
<p class="muted">{{ subtitle }}</p>
<h2>Result: <span class="badge {{ verdict }}">{{ verdict }}</span></h2>
{% if findings %}
<table><tr><th>Severity</th><th>Device</th><th>Check</th><th>Finding</th></tr>
{% for f in findings %}<tr><td><span class="badge {{ f.severity }}">{{ f.severity }}</span></td>
<td>{{ f.device }}</td><td>{{ f.check }}</td><td>{{ f.message }}</td></tr>{% endfor %}
</table>
{% else %}<p>No findings.</p>{% endif %}

{% for name, dev in snapshot.devices.items() %}
<h2>{{ name }} <span class="muted">({{ dev.platform }})</span></h2>
{% if not dev.reachable %}<p class="badge CRITICAL">unreachable: {{ dev.error }}</p>{% else %}
<table><tr><th>BGP peer</th><th>AS</th><th>State</th><th>Prefixes</th><th>Up/Down</th>
{% if pre %}<th>Before</th>{% endif %}</tr>
{% for peer, p in dev.bgp.items() %}
<tr><td>{{ peer }}</td><td>{{ p.asn }}</td><td class="{{ 'up' if p.up else 'down' }}">{{ p.state }}</td>
<td>{{ p.prefixes if p.prefixes is not none else '-' }}</td><td>{{ p.uptime }}</td>
{% if pre %}{% set b = (pre.devices.get(name, {}).get('bgp') or {}).get(peer) %}
<td>{{ (b.state ~ ' / ' ~ (b.prefixes if b.prefixes is not none else '-')) if b else 'new' }}</td>{% endif %}</tr>
{% endfor %}</table>
{% if dev.ipsec %}<table><tr><th>IKEv2 peer</th><th>Status</th></tr>
{% for r, s in dev.ipsec.items() %}<tr><td>{{ r }}</td><td class="{{ 'up' if s == 'READY' else 'down' }}">{{ s }}</td></tr>{% endfor %}
</table>{% endif %}
<table><tr><th>Interface</th><th>IP</th><th>Status</th><th>Protocol</th></tr>
{% for i, v in dev.interfaces.items() %}<tr><td>{{ i }}</td><td>{{ v.ip or '-' }}</td>
<td class="{{ 'up' if v.up else ('' if v.admin_down else 'down') }}">{{ v.status }}</td><td>{{ v.protocol }}</td></tr>{% endfor %}
</table>
<p class="muted">Routes in table: {{ dev.route_total if dev.route_total is not none else 'n/a' }}</p>
{% endif %}{% endfor %}
</body></html>
""")


def render(title, subtitle, snapshot, findings, verdict, pre=None):
    return _TEMPLATE.render(title=title, subtitle=subtitle, snapshot=snapshot,
                            findings=[f.to_dict() for f in findings], verdict=verdict, pre=pre)
