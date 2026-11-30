# Accept Uzbek som (UZS)

Branch: `pr-0-uzs`

Merchants in Tashkent can now take payments in UZS. The acquirer added UZS last week. ISO 4217
gives UZS two decimal places, so 1 som is 100 tiyin, like KZT.

- Add `UZS` to `MINOR_UNITS`
- Test parsing and formatting of a UZS amount
