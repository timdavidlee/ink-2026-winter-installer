# PAY-611: Acquirer rate limit on status calls

Since Monday the acquirer has answered about 2% of our status calls with 429 at peak. Most of
those calls come from merchant dashboards polling. Cut the number of status calls we make.
