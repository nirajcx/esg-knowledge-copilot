# ESG Knowledge Copilot · recording script

Aim for 5½ minutes. The assignment allows a 5–10 minute recording. Pause on each citation and let the viewer read the result. Use the [extended walkthrough](demo_walkthrough.md) for live questions.

## Before recording

- Start the local database, API, worker and frontend using the [README](../README.md). Use a clean demo workspace with synthetic documents only. Check for conflicting facility and factor rows. Keep existing customer data untouched.
- Sign in off camera in separate browser profiles as an administrator with Finance access and a Staff analyst without Finance in the same tenant. Hide credentials, notifications, private tabs and the bookmarks bar.
- Unzip the demo files. Upload the three Staff files in advance, then show the Finance upload on camera. Wait for processing. Use **Tenant only** and **Retrieval only**, with a new chat for each question. Rehearse first. These expected results were checked at the API with inference and embeddings disabled.
- Open the report at pages 6 and 7 in separate tabs. Keep private exports and raw grade packets closed.

## 0:00–0:30 · Start on the Copilot

“An ESG analyst needs to explain a number to an auditor. I’ll show where the number came from, how access changes the answer, and how I tested the model separately from retrieval. All four files in this demo are fictional.”

## 0:30–1:30 · Documents and a source

Show retention.txt, buildings.csv and usage.csv under Staff. Upload factor.csv under Finance. Once ready, switch to Copilot and ask **How long are audit logs kept?** Open the first citation and its source text.

“The policy says 18 months. I can open the passage, check its version and verify the wording. This example uses retrieval only. The factor file has narrower permissions because the next question depends on who can read it.”

## 1:30–2:15 · Calculation details

Ask **What were Blue Mill's Scope 2 emissions in June 2024 (location-based)?** Show the three sources and expand the arithmetic.

“The facility record connects Blue Mill to its region. The meter row gives 10,000 kilowatt-hours. The fictional grid factor is 0.5 kilograms of CO2 equivalent per kilowatt-hour. Multiplication gives 5,000 kilograms, or 5.00 tonnes. The application calculates that value directly.”

## 2:15–3:00 · Restricted and missing evidence

Repeat the exact calculation in the analyst profile. Show the absence of citations. Return to the admin profile and ask **What is the biodiversity target for Willow Preserve?**

“The analyst can read the usage file but cannot use the Finance factor. The answer is withheld. Even the administrator gets no figure for Willow Preserve because there is no supporting record.”

## 3:00–4:00 · Training Studio and report page 6

Show the question reservation, draft review and cost estimate controls. Switch to the recovery diagram. Keep the demo tenant separate from the earlier recovery run.

“I reserve test questions before making examples. An administrator reviews the training set and exports a snapshot. Training runs manually in a free Colab GPU session. In a separate synthetic test I restored a checkpoint from step ten in a new runtime. The parent adapter matched, all ten earlier losses were preserved and steps eleven and twelve finished. This verifies recovery. The resulting adapter remains a candidate.”

## 4:00–5:00 · Report page 7

Point at the denominators before describing the results.

“On the original API regression, 48 of 50 statuses matched expectations. Neither arm called the generator. On a harder development set, routing and guard changes improved status matches from seven to 23 out of 30. Only one generated answer was served. The historical holdout scored eleven out of thirty before later fixes. I kept that result frozen. I would need fresh unseen cases to measure generalization.”

## 5:00–5:30 · Registry and close

Show model versions and rollback controls without changing the active release.

“My recommendation is a supervised demo. The reviewer can trace a calculation and inspect evidence. Before wider deployment I would test on new unseen questions, review failures independently and measure the full system under concurrent load.”
