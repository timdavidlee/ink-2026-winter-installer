# FX quotes for the checkout page

Branch: `pr-2-fx-quote`

Adds `GET /v1/fx/quote?base=KZT&quote=USD&amount=10000.00`. The checkout page calls it to show a
card holder the price in their own currency, with our 1.5% FX markup, before they pay.
