# Your first order in ResilienceIQ

Imagine you run a factory. A supplier says the chips will arrive a week late. Your client still expects 100 controllers by 19 December. Should you pay extra for faster shipping?

**ResilienceIQ helps you decide what to do, gets approval and checks whether the client actually received the order.** Everything in this example is fictional.

## First run · about two minutes

[Open the practice order](http://127.0.0.1:8766/#guide). If the page is unavailable, double-click **Start.bat** on Windows or **Start.command** on macOS and leave the console open. See [Windows setup](../WINDOWS.txt) for first-time installation. Practice needs no password. You play all three people. Each exercise starts with a clean copy of the order.

| Click | What just happened |
| --- | --- |
| **Analyse email** | The app reads PO-4821 and a seven-day delay. PO means purchase order, the reference the factory gave its supplier. The matching client order is SO-7816. |
| **Compare all six plans** | See how waiting, express freight, a backup supplier, moving stock, changing shifts or combining actions affect the cost and delivery date. There are only 20 spare chips at another site. Moving them cannot cover a shortage of 60. |
| **Request approval** | As the client, send the recommended express shipment for review. This spends nothing. |
| **Approve ₹250** | As the client, allow the factory to spend ₹250 on this plan. Try **Send back** to see what happens if you disagree. |
| **Run simulated worker** | A software robot records the instruction. Nobody contacts the supplier. The order stays open while the factory waits for delivery evidence. |
| **Verify client receipt** | As the client, use a sample receipt confirming all 100 controllers arrived on 19 December. The case closes. Use **Save result** before leaving if you want a copy. |

**Where the ₹750 comes from**  
The factory has 40 chips and needs 60 more. The 60 were due on 16 December. A seven-day delay puts them on 23 December. Making and sending the controllers takes two more days. Delivery on 25 December is six days late. The contract charges ₹200 per late day up to ₹1,000, so waiting would cost ₹1,000. Express freight brings the chips on 17 December. The client receives the order on time for a ₹250 shipping fee. The estimated benefit is ₹1,000 − ₹250 = **₹750**. The ₹10,000 on the dashboard is the value of the whole order. It is separate from the late fee.

## Second run · what if express shipping fails?

Choose **Try again**. Repeat the same steps until the worker finishes. Choose **Report missing chips**. The warehouse found zero of the 60 expected chips on 17 December. The app reopens the case and rules out the failed option.

Request the backup supplier, approve ₹400, run the worker and verify delivery. The order arrives on 20 December, one day late. The first ₹250 was already spent. Add ₹400 for the second attempt and ₹200 for lateness. Total cost is **₹850**, or ₹150 below the estimated cost of waiting.

One more experiment — use **Start over** and change “7 days” to “1 day” in the email. Delivery still fits the promised date, so the app recommends spending ₹0.

## When you are ready for the saved workspace

Choose **Exit guide**. On Windows, open the project folder in File Explorer and then open `.runtime`. On Mac, open the project folder in Finder, press **Command + Shift + G** and enter `.runtime`. Use the matching private password file below. Keep passwords on your computer. Practice results never appear in the saved workspace.

| Role and sign-in ID | Password file | What to do |
| --- | --- | --- |
| Client · `client` | user.txt | Choose **Command center → New signal → Use sample email** for PO-4825. Analyse it and request **Expedite shipment**. |
| Client · `client` | user.txt | Open **Actions**, select PO-4825, check the ₹520 price and approve. |
| Client · `client` | user.txt | Return to PO-4825 and select **Run local worker**. The case should say **Verifying**. |
| Client · `client` | user.txt | Open PO-4825 in **Actions**. Select **Client delivery**, enter a new reference such as DEMO-4825-A, date 19 December 2026 and quantity 180. Select **Verify record**. Check **Memory** for the ₹520 result. |

Stay in the demo client profile through approval, execution and verification. If PO-4825 already has a case, open it and read **Next step**. A second email for the same order will be declined. Saved workspace actions persist after closing the app.

## What do the names mean?

- **Business twin** shows how a supplier, chips, the factory batch and a client order are connected.
- **BusinessPulse** compares delivery dates and prices. It picks the lowest cost available plan including late fees. A tie favours fewer late days, then a lower fee.
- **ExceptionIQ** shows what went wrong, the evidence, the contract terms and similar previous cases. A person approves the plan.
- **Digital Worker** records the approved instruction. **Verifying** means the client receipt is still missing. **Memory** shows the outcome after verification.
- **SLA** means the delivery promise and the agreed consequences of missing it.

The app reads pasted or sample messages using rules. Use a known PO and a single delay of 1 to 21 days. It has no inbox connection. The sample calendar starts on 14 December 2026. No real order or payment is placed.

For the optional robot test see [UiPath setup](UIPATH_INTEGRATION.md). For the full role-by-role recovery demonstration see [Demo script](DEMO_SCRIPT.md).

## Two orders need the same production line

Use the saved workspace. Both orders need 100 units by Saturday 19 December 2026. The same supplier reports a seven-day delay for each. The difference is when each order can use Line 11.

1. As **Client**, select **Import orders → Preview two orders on one line**. Check the reserved days and select **Import 2 orders**. Preview alone leaves the workspace unchanged. If the orders already exist, skip this step.
2. As **Client**, refresh. Select **New signal**, paste `PO-9011 delayed by 7 days` and choose **Analyse signal**. The schedule shows the second reservation with no forecast yet.
3. Repeat with `PO-9012 delayed by 7 days`. In **Line 11 · Shared production schedule**, select the other PO to switch orders. You can also press Command+K or Ctrl+K and search by PO.
4. Request the recommended plan on each order. Approve each separately as **Client**. As **Client**, run the local worker on both.
5. As **Client**, choose **Client delivery** for each job. Use 100 units on 19 December 2026 for both. Give each receipt a different reference, for example `LINE11-A` and `LINE11-B`. Check **Memory** for two results.

| Order | Reserved starts | Materials ready | Start | Why the plan differs | Cost |
| --- | --- | --- | --- | --- | --- |
| PO-9011 | Mon, Wed, Fri | Thu 17 Dec | Fri 18 Dec | Express freight alone would deliver Sunday and add a ₹200 penalty. A ₹110 extra shift saves a day. | ₹360 |
| PO-9012 | Tue, Thu, Sat | Thu 17 Dec | Thu 17 Dec | Production can start immediately. Express freight is enough. | ₹250 |

Both plans forecast Saturday delivery. Only separate client receipts confirm it. To test failure instead, choose **Warehouse receiving** with zero units on 17 December for PO-9011. The warehouse checks the expected arrival day even though production starts later.
