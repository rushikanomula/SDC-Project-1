"""Shared behavioural features for training exports and current MySQL rows."""

from collections import defaultdict, deque

import numpy as np

FEATURES = [
    "Recency",
    "Frequency",
    "Monetary",
    "UnitReturnRate",
    "CancellationInvoiceRate",
    "RapidPairs",
]


def profile(lines, reference):
    lines = lines.sort_values(["time", "cancel", "line"], kind="stable")
    sales = defaultdict(deque)
    pairs = 0
    for row in lines.itertuples():
        queue = sales[(str(row.stock).casefold(), abs(row.qty))]
        if not row.cancel:
            queue.append(row.time)
        else:
            while queue and (row.time - queue[0]).total_seconds() > 3600:
                queue.popleft()
            if queue:
                queue.pop()
                pairs += 1
    purchased = lines.qty.clip(lower=0).sum()
    returned = -lines.qty.clip(upper=0).sum()
    frequency = lines.invoice.nunique()
    return [
        (reference - lines.time.max()).days,
        frequency,
        (lines.qty * lines.price).clip(lower=0).sum(),
        returned / purchased if purchased else np.nan,
        lines.loc[lines.cancel, "invoice"].nunique() / frequency,
        pairs,
    ]
