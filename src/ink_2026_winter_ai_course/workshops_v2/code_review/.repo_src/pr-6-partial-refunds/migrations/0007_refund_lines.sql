-- Partial refunds: which line items a refund covers.
CREATE TABLE refund_lines (
    refund_id TEXT NOT NULL REFERENCES refunds (refund_id),
    sku TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (refund_id, sku)
);

CREATE INDEX refund_lines_by_sku ON refund_lines (sku);
