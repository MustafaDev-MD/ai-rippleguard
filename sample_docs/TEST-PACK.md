# Vendor policy test pack

Use a new demo workspace to try document indexing, model training, and impact prediction. The PDFs and the 288 historical-outcome rows are fictional test data.

1. Open **Documents → Upload PDFs** and index each of the three 24-page PDFs under its matching department tag. Open **Indexed policies** to review each policy's clauses.
2. Open **Dependency graph** and inspect sections on vendor payment deadlines, high-value invoice approvals, or audit evidence retention.
3. Optionally import `fictional-impact-outcomes.csv` in **Impact analysis → Observed outcomes**. The workspace model trains automatically when enough outcomes are available.
4. Switch to **Predict**, select **All departments**, and submit one of the changes below. Open a source clause to compare the predicted impact with the underlying policy.
5. Review the generated department assessment. Check possible benefits, risks, affected roles, and their source clauses. Confirm the saved run appears in **History**.

For the presentation, start with the retention change. Open Finance, Compliance, and Procurement and show the indexed 90-day rule beside the proposed 365-day value. Check the PDF page under each affected group. Run the parental leave example to demonstrate what happens when the workspace contains no supporting rule.

| Proposed change | Source clauses to inspect |
| --- | --- |
| Increase the deadline for approved vendor invoices from 15 to 30 business days. | Vendor payment deadlines in Finance and Procurement, with related Compliance controls. |
| Require independent double approval on vendor invoices starting at $2,500 instead of $5,000. | High-value invoice approval controls across Finance, Procurement, and Compliance. |
| Retain vendor invoice records, approvals, and payment audit logs for 365 days instead of 90 days. | Audit evidence retention clauses across all three PDFs. |
| Add a 10-business-day employee parental leave policy. | This pack covers supplier operations. The assessment should report that it found no supporting indexed clause. |

Model predictions and scores can vary across training runs. Evaluation on the synthetic outcomes measures behavior on this test pack only.
