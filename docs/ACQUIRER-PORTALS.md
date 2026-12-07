# Acquirer redirect URLs (NETC merchant search → acquiring bank)

The NETC merchant search (`rajmargyatra.nhai.gov.in/nhai/api/monthlypassredirect`) maps every
merchant to an acquirer ID. Submitting `merchant=<plazaCode>~<acquirerId>` plus the captcha to
`POST /NETCMerchantPage/tollPlazaSelect.htm` returns:

    "<actionURL>~<token>"

The page's JS sets the form action to the first part and posts the second part as `bankData`; the
token is per-request and short-lived. Below is the action URL observed for each acquirer ID on
2026-12-06 (one plaza per ID; the captcha is a static, case-sensitive image — see docs/COVERAGE.md).

| acquirerId | plazas | action URL (redirect target) | reading |
|---|---|---|---|
| 720377 | 718 | https://etoll.idfcbank.com/AcqPassIssuance/issuenewpass | IDFC FIRST Bank |
| 720301 | 446 | https://acqweb.icici.bank.in/ONLINEPASS/OnlinePass.aspx | ICICI Bank (national) |
| 720039 | 311 | https://netcacq.airtelpayments.bank.in:443/netc-acquiring-online-pass/home | Airtel Payments Bank |
| 720022 | 280 | https://kotaknetcacq-onlinepass.comvision.io/pass/purchase | Kotak via Comvision |
| 720303 | 222 | https://fastagmhlogin.icici.bank.in/MTMSPG/Index | ICICI (Maharashtra instance) |
| 720026 | 191 | https://idbi.sprintpays.com/OnlinePass/ | IDBI via SprintPay |
| 720201 | 152 | https://etcdata.hitachi-payments.com/MonthlyPassEPay.aspx | Hitachi Payments (processor; bank unnamed) |
| 720233 | 128 | https://onlinepass.maximusinfoware.in/yes/PassIssuance.aspx | Maximus tenant (bank unnamed) |
| 720532 | 46 | https://netc-acq.airtelbank.com:9443/MTMSPG | Airtel Payments Bank (second ID) |
| 700013 | 35 | https://acquirerportal.axis.bank.in/MTMSPG | Axis Bank |
| 720036 | 29 | https://jioonlinepass.maximusinfoware.com/yes/PassIssuance.aspx | Jio Payments Bank via Maximus |
| 720037 | 19 | https://iblonlinepass.maximusinfoware.com/yes/PassIssuance.aspx | Indian Bank via Maximus |
| 700002 | 9 | https://fastag.hdfcbank.com:8083/NPCILocalPassIssuance/Index | HDFC Bank |
| 720030 | 3 | https://myfastagnation.co/OnlinePass/ | host dead (NXDOMAIN 2026-12-06); bank unnamed |
| 720041 | 1 | https://apbletc.viaplus.com/ACQOnlinePass/OnlinePass.aspx | ViaPlus (processor; bank unnamed) |

Notes
- The URL proves where the *redirect* goes (an acquirer or its processor tenant), not by itself
  which legal bank owns the acquiring licence where the host is a tenant (`comvision.io`,
  `maximusinfoware.*`, `sprintpays.com`, `viaplus.com`, `hitachi-payments.com`).
- `netcacq.airtelpayments.bank.in` carries `:443` and `netc-acq.airtelbank.com` carries `:9443`;
  both were observed as printed. Do not "clean" them — they are what the redirect returns.
- Re-capture after any merchant-search refresh; the acquirerId→URL mapping can move.
