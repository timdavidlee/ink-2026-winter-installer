# Refuse refunds after the 30-day window

Branch: `pr-5-refund-window`

The card schemes accept refunds up to 30 days after capture. After that the acquirer rejects
them, and support has to undo the refund by hand. `check_refund` now refuses them up front.
