SELECT comparison_id, customer_id, saved_at,
       result->>'$.invoice_no' AS cancellation,
       result->>'$.occurred_at' AS reference_time,
       result->'$.before.inputs' AS before_inputs,
       result->'$.after.inputs' AS through_inputs,
       result->>'$.before.cluster' AS before_cluster,
       result->>'$.after.cluster' AS through_cluster,
       result->>'$.evidence.sale.invoice_no' AS supporting_sale
FROM pattern_comparisons WHERE customer_id = 12346
ORDER BY comparison_id DESC LIMIT 5;
