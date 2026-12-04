# Kestrel Outfitters: database guide

Kestrel Outfitters is an online retailer of outdoor, electronics, home, and apparel goods. It sells to customers in 15 countries. The database is one SQLite file, read-only, with 19 tables.

- **Time span:** orders from 2025-01-01 to 2026-06-30. The data is a snapshot taken at 2026-06-30 23:59:59
- **Time zone:** every timestamp is UTC, stored as text `YYYY-MM-DD HH:MM:SS`. Dates are `YYYY-MM-DD`
- **Money:** every `..._cents` column is an integer number of US cents. Divide by 100 for dollars
- **Same names on the hidden data:** regions, countries, categories, products, suppliers, warehouses, carriers, and promotions are the same on the hidden copy. Customers, orders, and everything after them change

## Tables

| Table | One row per | Key columns |
|---|---|---|
| `regions` | sales region (4) | `region_id`, `name` |
| `countries` | country (15) | `country_code` (ISO 2-letter, e.g. `US`), `name`, `region_id` |
| `customers` | customer (2,400) | `customer_id`, `email`, `first_name`, `last_name`, `country_code`, `signup_date`, `segment`, `loyalty_tier`, `marketing_opt_in`, `referred_by_customer_id` |
| `categories` | category (16) | `category_id`, `name`, `parent_category_id` |
| `suppliers` | supplier (8) | `supplier_id`, `name`, `country_code` |
| `products` | product (144) | `product_id`, `sku`, `name`, `category_id`, `supplier_id`, `list_price_cents`, `unit_cost_cents`, `launched_on`, `discontinued_on` |
| `warehouses` | warehouse (4) | `warehouse_id`, `name`, `country_code` |
| `promotions` | promo code (7) | `promo_code`, `description`, `discount_pct`, `starts_on`, `ends_on` |
| `orders` | order (~15,000) | `order_id`, `customer_id`, `ordered_at`, `status`, `channel`, `promo_code`, `shipping_fee_cents` |
| `order_items` | product line on an order | `order_item_id`, `order_id`, `product_id`, `quantity`, `unit_price_cents`, `discount_cents` |
| `payments` | payment attempt or refund | `payment_id`, `order_id`, `paid_at`, `method`, `amount_cents`, `status` |
| `shipments` | parcel sent for an order | `shipment_id`, `order_id`, `warehouse_id`, `carrier`, `shipped_at`, `delivered_at` |
| `returns` | return of an order line | `return_id`, `order_item_id`, `returned_at`, `quantity`, `reason`, `refund_cents` |
| `reviews` | product review | `review_id`, `product_id`, `customer_id`, `rating`, `reviewed_at` |

### Finance and support tables

What these columns mean, and the finance measures built on them, are in the company handbook: start at [handbook/index.md](handbook/index.md).

| Table | Columns |
|---|---|
| `currencies` | `country_code`, `currency_code` |
| `fx_rates` | `currency_code`, `rate_date`, `rate` |
| `tax_rates` | `country_code`, `valid_from`, `rate_bp` |
| `marketing_spend` | `spend_id`, `channel`, `spend_date`, `amount`, `recorded_on`, `corrects_spend_id` |
| `support_tickets` | `ticket_id`, `customer_id`, `order_id`, `topic`, `opened_at`, `closed_at`, `status_code`, `merged_into_ticket_id` |

## Columns that need care

- **`categories`:** a two-level tree. The 4 top-level categories (`Outdoor`, `Electronics`, `Home`, `Apparel`) have `parent_category_id` NULL. Each has 3 subcategories (for example `Camping`, `Footwear`). Every product belongs to a subcategory, never to a top-level category
- **`customers.segment`:** `consumer` or `business`
- **`customers.loyalty_tier`:** `standard`, `silver`, or `gold`, as of the snapshot
- **`customers.referred_by_customer_id`:** the customer who referred this one, or NULL
- **`products.list_price_cents`:** today's price. `order_items.unit_price_cents` is the price paid at the time, which can differ
- **`products.discontinued_on`:** NULL while the product is still sold
- **`orders.status`:** `pending` (not shipped yet), `shipped` (at least one parcel on its way, not all delivered), `delivered` (every parcel delivered), or `cancelled`
- **`orders.channel`:** `web`, `mobile`, or `marketplace`
- **`orders.promo_code`:** NULL when no promotion was used. One promo code at most per order
- **`order_items.discount_cents`:** the promotion discount on the whole line (all units together)
- **`payments.status`:** `captured` (money taken), `failed` (attempt declined, no money taken), or `refunded` (a captured amount given back after a cancellation). A failed attempt is usually followed by a captured one
- **`payments.method`:** `card`, `paypal`, `bank_transfer`, or `gift_card`
- **`shipments`:** an order can ship in more than one parcel. Cancelled and pending orders have no shipments. `delivered_at` is NULL while the parcel is in transit
- **`shipments.carrier`:** `UPS`, `FedEx`, `DHL`, `PostNL`, `SingPost`, or `Correios`
- **`returns`:** a return covers some or all units of one order line (`quantity` is at most the line's quantity). Only delivered orders have returns. Return refunds are not in `payments`
- **`returns.reason`:** `damaged`, `wrong_size`, `not_as_described`, or `changed_mind`

## Business definitions

Use these whenever a question uses the term.

| Term | Definition |
|---|---|
| Valid order | An order whose `status` is not `cancelled` |
| Line amount | `quantity * unit_price_cents - discount_cents` for one order line |
| Net sales (revenue) | Sum of line amounts over valid orders. Excludes shipping fees and is not reduced by returns |
| Gross sales | Sum of `quantity * unit_price_cents` over valid orders, before discounts |
| Order value | Net sales of one valid order (its line amounts summed) |
| Average order value (AOV) | Net sales divided by the number of valid orders |
| Units sold | Sum of `quantity` over lines of valid orders |
| Refunds | Sum of `returns.refund_cents` |
| Net sales after returns | Net sales minus refunds |
| Gross margin | Net sales minus `quantity * products.unit_cost_cents` summed over the same lines |
| Return rate (units) | Units returned divided by units sold, over the same orders |
| Returns on orders from a period | When a question ties returns to orders, sales, or units "in" a period, the period picks the orders (by `ordered_at`), and every return on their lines counts, whenever it was made. "Returns made in" a period uses `returns.returned_at` instead |
| Captured amount | Sum of `amount_cents` over payments with status `captured`, including captures later refunded on a cancelled order. Payment refunds are their own `refunded` rows (not the same as Refunds above, which are returns) and are not subtracted unless the question says so. Failed attempts never count |
| Customer and product attributes | `segment`, `loyalty_tier`, `marketing_opt_in`, and `discontinued_on` are as of the snapshot; nothing is stored per order |
| Active customer | A customer with at least one valid order in the period asked about |
| New customer in a month | A customer whose first valid order falls in that month |
| Order month, order date | Taken from `orders.ordered_at`. "Shipped in" uses `shipments.shipped_at`; "delivered in" uses `shipments.delivered_at` |
| Delivery time | `delivered_at - shipped_at` of a parcel, in fractional days (for example `julianday(delivered_at) - julianday(shipped_at)`), not whole calendar days |
| Order fulfilment time | From `ordered_at` to the last `delivered_at` of a delivered order, in fractional days |
| Quarter | Calendar quarter: Q1 is January to March |
| Day windows | "Within 90 days", "more than 5 days", and the like compare timestamps in fractional days (`julianday` differences), not calendar dates |

## Answer conventions

- **Money:** answer in US dollars, rounded to 2 decimal places, unless the question asks for cents
- **Rates and shares:** answer as a percentage rounded to 2 decimals (12.34 means 12.34%), unless the question says otherwise
- **Averages:** rounded to 2 decimals
- **Names:** use the name as stored (product name, category name, country name)
- **Lists:** in the order the question asks for. Ties are broken by name, A to Z, unless stated
