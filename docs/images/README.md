# Screenshots

Add these after the first live build (they are the strongest evidence in the README):

1. `grafana-dashboard.png`: Hybrid Lab dashboard with both tunnels UP and BGP established
2. `telegram-alert.png`: the alerts from runbook step 6 (tunnel shut) and their recoveries
3. `tgw-route-tables.png`: AWS console, rt-shared and rt-spoke routes
4. `edge-bgp.png`: `show bgp ipv4 unicast summary` and `show crypto ikev2 sa` on the edge
5. `segmentation-ping.png`: app-prod to app-dev ping failing, app-prod to on-prem working
6. `s3-versions.png`: versions list for `configs/edge-csr1.cfg`
7. `rebuild-time.png`: terminal output of `make rebuild`

Blur or crop your public IP and account ID.
