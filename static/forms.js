import { api, esc, dialog, empty, formError, opts, pill, icon, refreshMeta, toast, fmtTime } from "./ui.js";

export function reviewerFields(record = {}) {
  return `<div class="fields two"><label>Reviewer name <span class="subtle">(optional)</span><input name="reviewer_name" maxlength="80" value="${esc(record.reviewer_name || "")}" autocomplete="name"></label><label>Role (recorded, not enforced)<select name="reviewer_role"><option value="">Not specified</option>${opts(["Analyst", "Review lead", "Store operations"], record.reviewer_role)}</select></label></div>`;
}
export function reviewerData(values) {
  return { reviewer_name: values.reviewer_name?.trim() || null, reviewer_role: values.reviewer_role || null };
}

export function customerForm(record, onSaved) {
  const edit = Boolean(record);
  dialog(
    edit ? "Edit customer #" + record.customer_id : "Add customer",
    `<div class="fields">
    ${edit ? "" : `<label>Customer number<input name="customer_id" type="number" min="1" max="2147483647" required autofocus></label>`}
    <label>Country <span class="subtle">(optional)</span><input name="country" maxlength="100" value="${esc(record?.country)}" autocomplete="country-name"></label></div>`,
    edit ? "Save customer" : "Create customer",
    async (values) => {
      const data = edit
        ? { country: values.country || null }
        : { country: values.country || null, customer_id: Number(values.customer_id) };
      const saved = await api(
        edit ? "/customers/" + record.customer_id : "/customers",
        edit ? "PUT" : "POST",
        data,
      );
      await onSaved(saved);
      toast(edit ? "Customer details saved." : "Customer created.");
    },
  );
}

export function reviewForm(cid, onSaved, fromTriage = false) {
  dialog(
    "New review",
    `<div class="fields">${reviewerFields()}<label>Customer number<input type="number" min="1" required name="customer_id" value="${esc(cid || "")}" placeholder="e.g. 12346"></label>
    <div class="fields two"><label>Order ID<input name="order_id" maxlength="32" placeholder="e.g. 541431"></label><label>Product<input name="product" maxlength="255" placeholder="Product name"></label></div>
    <div class="fields two"><label>Purchase date<input name="purchase_date" type="date"></label><label>Reported return date<input name="return_date" type="date"></label></div>
    <div class="fields two"><label>Requested refund (£)<input name="refund_amount" type="number" min="0" step="0.01"></label><label>Product condition<input name="product_condition" maxlength="100"></label></div>
    <label>Return reason<input name="return_reason" maxlength="500"></label>
    <label>Shipping information<input name="shipping_information" maxlength="500"></label>
    <div id="review-evidence-fields">${empty("Choose a customer", "Their saved cancellations determine the review priority.")}</div>
    <label>Opening note <span class="subtle">(optional)</span><textarea name="note" maxlength="5000" placeholder="What should the analyst verify?"></textarea></label></div>`,
    "Create review",
    async (values) => {
      const saved = await api("/reviews", "POST", {
        from_triage: fromTriage,
        ...reviewerData(values),
        customer_id: Number(values.customer_id),
        cancellation_id: values.cancellation_id ? Number(values.cancellation_id) : null,
        note: values.note,
        order_id: values.order_id || null,
        product: values.product || null,
        purchase_date: values.purchase_date || null,
        return_date: values.return_date || null,
        refund_amount: values.refund_amount || null,
        return_reason: values.return_reason || null,
        product_condition: values.product_condition || null,
        shipping_information: values.shipping_information || null,
      });
      await onSaved(saved);
      toast("Review created.");
    },
    {
      afterOpen: (form) => {
        let request = 0,
          timer;
        const edited = new Set();
        const evidenceFields = ["order_id", "product", "purchase_date"];
        for (const name of evidenceFields) form.elements[name].oninput = () => edited.add(name);
        function fillFromEvidence(ev) {
          const sale = ev.sale;
          const line = ev.cancellation || sale;
          const values = {
            order_id: sale?.invoice_no || "",
            product: line?.product_name || "",
            purchase_date: sale?.occurred_at?.slice(0, 10) || "",
          };
          for (const name of evidenceFields) if (!edited.has(name)) form.elements[name].value = values[name];
        }
        async function showEvidence(line = "") {
          const seq = ++request,
            cid = form.elements.customer_id.value,
            area = form.querySelector("#review-evidence-fields"),
            save = form.querySelector("[type=submit]");
          save.disabled = true;
          if (!cid) {
            area.innerHTML = empty("Enter a customer number");
            return;
          }
          try {
            const data = await api(
              "/customers/" +
                encodeURIComponent(cid) +
                "/evidence" +
                (line ? "?cancellation_id=" + encodeURIComponent(line) : ""),
            );
            if (seq !== request) return;
            fillFromEvidence(data.evidence);
            area.innerHTML = `<label>Evidence line<select name="cancellation_id"><option value="">Suggested from saved history</option>${data.choices.map((r) => `<option value="${r.line_id}" ${String(r.line_id) === String(line) ? "selected" : ""}>${esc(r.invoice_no)} · ${esc(r.stock_code)} · ${esc(fmtTime(r.occurred_at))}</option>`).join("")}</select></label>
            <small class="field-help">Order and product details use the selected invoice evidence. Enter any reported return or refund details separately.</small>`;
            area.querySelector("select").onchange = (e) => showEvidence(e.target.value);
            save.disabled = false;
          } catch (err) {
            if (seq === request) area.innerHTML = formError(err.message);
          }
        }
        form.elements.customer_id.oninput = () => {
          ++request;
          edited.clear();
          for (const name of [
            ...evidenceFields,
            "refund_amount",
            "return_date",
            "return_reason",
            "product_condition",
            "shipping_information",
            "note",
          ])
            form.elements[name].value = "";
          form.querySelector("[type=submit]").disabled = true;
          clearTimeout(timer);
          timer = setTimeout(() => showEvidence(), 220);
        };
        showEvidence();
      },
    },
  );
}
