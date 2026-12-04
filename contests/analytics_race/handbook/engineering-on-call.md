# Engineering On-Call Handbook

**Owner team:** Platform Engineering (Reliability working group)
**Last updated:** 2026-06-15
**Applies to:** Everyone on an engineering rota, their managers, and anyone who might need to wake an engineer up
**Status:** Living document. Pull requests to the handbook repo are welcome, and the group reads every one.

---

## 0. TL;DR

- One primary and one secondary engineer are on call each week. Handover is Tuesday at 10:00 a.m. Pacific time.
- If something is broken and shoppers or the warehouses can feel it, **page first and investigate second**.
- Incidents are rated **SEV1 to SEV4**. SEV1 is the worst. If you are torn between two levels, pick the higher one. You can always lower it later.
- Every SEV1 and SEV2 gets a written postmortem. They are blame-free. We look at systems, not people.
- There is a deploy freeze during peak season and over the year-end holidays. The dates are in section 7.
- You are never alone. If you are stuck for 15 minutes, escalate.

## 1. Why we do on-call

Kestrel's website, warehouse systems, and internal tools run all day and all night, and shoppers in other time zones do not know that it is two in the morning in Portland. On-call exists so that a real, rested person can respond when something breaks. We try to make it as humane as we can: shorter shifts, a fair rota, paid compensation, and a strong push to fix the things that wake people up.

The long-term goal is a quiet pager. Every page that did not need a human is a bug in our monitoring, and we fix those bugs as a priority.

## 2. The rotation

### 2.1 Structure

We run four rotations, each with a primary and a secondary.

| Rotation | Covers | Typical team size |
|---|---|---|
| Storefront | Website, mobile app, search, product pages | 8 |
| Checkout and Accounts | Cart, checkout, sign-in, customer accounts | 6 |
| Fulfillment Systems | Warehouse control, scanners, label printing, carrier connections | 7 |
| Platform | Cloud infrastructure, networking, deployment tools, shared services | 6 |

- **Primary:** Receives the first page. Responsible for acknowledging, triaging, and leading the response.
- **Secondary:** Receives a page if the primary does not answer within 10 minutes. Also helps with a big incident, and is the backup if the primary needs a break.
- **Incident commander (IC):** For SEV1 and SEV2, the primary may hand the lead role to a trained IC so that they can focus on fixing. See section 5.

### 2.2 Schedule

- A shift runs for seven days, from Tuesday 10:00 a.m. to the next Tuesday 10:00 a.m., Pacific time.
- The rota is published for the next three months in the scheduling tool, and shows both names for every week.
- You are normally on the primary rota about once every six to eight weeks, and the secondary the week before or after.
- Swaps are fine. Agree with a colleague and update the tool yourself. If you cannot find a swap, ask your manager.
- New engineers shadow the pager for two weeks before joining the rota, and then do their first shift with a "buddy" secondary.

### 2.3 Compensation and time back

- A flat payment for each week on call, which is higher for the primary.
- Time off in lieu: if you are woken up between 10:00 p.m. and 6:00 a.m. for more than 30 minutes, you may start late the following morning. If you worked more than two hours overnight, take the following half-day, or the whole day, off. Your manager will not make you justify it.
- Holiday shifts are paid at a higher level and earn an extra day off.
- If you are sick, tell the secondary and your manager, and arrange a swap. Your health first.

## 3. How paging works

### 3.1 What triggers a page

A page is sent by the paging system when:

1. An automated alert crosses a threshold we have agreed is urgent, for example, shoppers cannot check out, or the warehouse label printers are unreachable.
2. A person triggers it manually, by using the "Page on-call" button or the `/page` command in chat.
3. A synthetic check, which is a script that imitates a shopper placing an order every minute, fails three times in a row.

Alerts should be **actionable** and **urgent**. If an alert does not meet both tests, it should send a message to the team room, not a page.

### 3.2 The paging ladder

| Step | Time since alert | Who is paged |
|---|---|---|
| 1 | 0 minutes | Primary, by push notification |
| 2 | 5 minutes | Primary again, by phone call |
| 3 | 10 minutes | Secondary, by push and phone call |
| 4 | 20 minutes | The rotation's engineering manager |
| 5 | 30 minutes | Director of Engineering |

Acknowledge a page by pressing the button in the app within five minutes. This stops the ladder from moving up.

### 3.3 When you get a page

1. **Acknowledge** the page within five minutes.
2. **Look** at the alert and the linked dashboard. Is the problem real? Is anyone affected?
3. **Open** an incident in the incident tool with `/incident start`, which creates a chat room and a timeline.
4. **Set a severity** (section 4), even if provisional.
5. **Communicate.** Post a short note in the incident room: "Looking at it. Primary is Name. Next update in 15 minutes."
6. **Fix or mitigate.** Your first goal is to stop the pain, not to find the root cause. Roll back, turn off a feature flag, add capacity, or move traffic.
7. **Escalate** if you need help. See the box below.
8. **Close** the incident when things are back to normal, and schedule the postmortem if required.

> **Escalate when:** you are not making progress after 15 minutes; you do not know the system; the problem is spreading; you need a decision that is above your pay grade; or you simply want a second pair of eyes. Escalating is never a sign of weakness.

## 4. Severity levels

Severity measures **impact**, not how hard the problem is to fix. A simple fix can be a SEV1, and a puzzle can be a SEV4.

| Level | Name | Definition | Examples | Response |
|---|---|---|---|---|
| **SEV1** | Critical | A core service is down or severely broken for most shoppers or for a whole warehouse. Safety is at risk or data may be exposed. | The checkout page will not load. Nobody can sign in. All label printers at Reno are offline. A security incident with personal data. | Page immediately, at any hour. All hands on deck. Incident commander assigned. Updates every 15 minutes. Leadership informed within 15 minutes. |
| **SEV2** | Major | An important feature is broken or very slow for many people, or a workaround exists but is painful. | Search returns no results for a major category. Carrier label creation is slow, so packing is delayed. The mobile app crashes on one operating system. | Page immediately, at any hour. Incident commander if the issue lasts over 30 minutes. Updates every 30 minutes. |
| **SEV3** | Minor | A smaller feature is broken or a small group is affected. A workaround is easy. | A seasonal banner shows the wrong image. A report in the internal tool will not export. One warehouse scanner model drops its connection now and then. | Handled in working hours. No overnight page. Fix within two working days. Update in the team room. |
| **SEV4** | Low | A cosmetic or minor problem with no real impact, or a problem noticed before it causes harm. | A typo on a rarely visited page. A warning in the logs. A dashboard that shows an outdated label. | Add it to the team's list of tasks and handle it as part of normal work. |

### 4.1 Deciding the level

Ask three questions:

1. **Who is affected?** Everyone, many, a few, or one?
2. **How badly?** Cannot do the task at all, can do it with difficulty, or can do it with a small nuisance?
3. **Can it wait until morning?**

Some rules of thumb:

- If shoppers cannot browse, add items to a cart, or check out, it is at least a SEV2, and a SEV1 if it affects most of them.
- If a warehouse cannot print labels, scan, or release work to pickers for more than 15 minutes, it is at least a SEV2.
- If there is any chance that personal data was exposed, it is a SEV1 until Information Security says otherwise. Call extension 4301 as well.
- If safety is involved, for example a warehouse control system that could move equipment unexpectedly, it is a SEV1 and the warehouse shift lead is called immediately.
- When in doubt, rate higher. It is much better to scale down than to scale up.

## 5. Running a SEV1 or SEV2

### 5.1 Roles

| Role | Job |
|---|---|
| **Incident commander (IC)** | Leads the response and keeps the big picture. Does not type commands. Decides who does what and when to escalate. |
| **Operations lead** | The engineer doing the technical work. Often the primary. |
| **Communications lead** | Posts updates in the incident room, the company status page, and the leadership channel. Gathers questions from other teams. |
| **Scribe** | Keeps a timeline of what was seen and what was done. Often someone from a nearby team. |
| **Subject experts** | Called in as needed, such as a network engineer or the owner of a warehouse service. |

In a SEV2, one person may take several roles. In a SEV1, we aim for each role to be a different person.

### 5.2 Communication

- **Incident room:** The working space for responders. Keep chatter low.
- **Status page:** For SEV1 and SEV2, the Communications lead posts an honest, plain-language update. "We are investigating a problem with checkout. Some shoppers may see errors." No jargon, no blame.
- **Leadership updates:** For SEV1, the IC or Communications lead sends a short summary to the leadership channel every 30 minutes.
- **Warehouse notifications:** For anything affecting a warehouse, the Fulfillment on-call phones the shift lead. Do not rely on a chat message.
- **Affected teams:** Tell the teams who answer shoppers' questions that an incident is happening and give them a sentence they can use.

### 5.3 Ending the incident

An incident is closed when:

- the problem has been fixed or mitigated and has been stable for 30 minutes,
- the status page is updated,
- the incident room records the final state,
- someone has been named to write the postmortem (SEV1 and SEV2), and
- the primary has handed anything left over to the day team.

## 6. Postmortems

A postmortem is a written review of what happened, why it happened, and what we will change. The aim is to learn, not to blame.

### 6.1 When we write one

| Severity | Postmortem |
|---|---|
| SEV1 | Always, within five working days |
| SEV2 | Always, within ten working days |
| SEV3 | Optional. Write one if the cause was surprising, or if it happened more than once. |
| SEV4 | No |
| Near miss | Welcome. A close call is a cheap lesson. |

### 6.2 Template

1. **Summary:** Two or three sentences. What happened, how long, who was affected.
2. **Impact:** What did shoppers, warehouses, or colleagues experience? Describe, do not exaggerate.
3. **Timeline:** Times in Pacific time, with the source for each fact.
4. **Root causes and contributing factors:** Usually there are several. Avoid "human error" as a cause. Ask why the system allowed it.
5. **What went well:** Alerts that fired, good decisions, lucky breaks.
6. **What went badly:** Places where we were slow or confused.
7. **Action items:** Each with an owner and a due date. Limit to what you will really do.
8. **Lessons:** What we want others to learn.

## 7. Deploy freeze windows

A deploy freeze limits changes to production during times when a mistake would be especially costly or hard to fix. During a freeze:

- Only **emergency changes** are allowed: fixes for a SEV1 or SEV2, urgent security patches, or changes required by law.
- Emergency changes need approval from the on-call manager, a second reviewer, and a note in the freeze log.
- Routine feature releases, refactors, experiments, and dependency upgrades wait.
- Work can continue on branches and in test environments. You may merge to a main branch if the release tool is set to hold it.
- Infrastructure changes, such as network changes or data service upgrades, are also frozen.

### 7.1 Calendar for 2026

| Window | Dates | Reason | Notes |
|---|---|---|---|
| Spring warehouse changeover | April 20 to April 24 | Reno scanner software update | Fulfillment Systems only |
| Mid-year system upgrade | August 3 to August 7 | Move to new cloud network layout | Platform only |
| **Peak season freeze** | **November 16 to December 6** | Busiest weeks for the storefront and warehouses | Full freeze for all rotations |
| **Year-end freeze** | **December 21 to January 3** | Holiday coverage is thin | Full freeze, then a gradual restart |

Notes:

- The first week after a freeze is a "soft return". Release only small, easy-to-undo changes, and release them in the morning.
- Plan your releases so you are not rushing before a freeze. A rush before a freeze is how problems start.
- No deploys on Fridays after 2:00 p.m. Pacific time, in any season, unless it is an emergency.
- No deploys when a SEV1 or SEV2 is open on the same service.
- Dates change from year to year. The Reliability group publishes the next calendar by the end of August.

### 7.2 Requesting an exception

1. Write a short note in the freeze-exception form: what the change is, why it cannot wait, how to roll it back, and who will watch it.
2. Get approval from your engineering manager and the on-call manager.
3. Tell the Fulfillment on-call if the change touches warehouse systems.
4. Deploy during working hours, with two people present.
5. Watch the dashboards for at least 30 minutes afterward.

## 8. Contacts

- Reliability working group: reliability@kestrel-outfitters.example
- Director of Engineering's office: extension 4500
- Information Security, 24 hours: extension 4301, or 1-800-555-0144 from outside the office
- Warehouse shift leads: Reno extension 5001, Columbus extension 5201
