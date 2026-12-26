# AI Personal Assistant --- Requirements Questionnaire and Answers

**Document purpose:** This document records the original discovery
questions and the user's answers for the proposed AI Personal Assistant
built on the existing OpenJarvis codebase.

**Editing note:** The answers have been rewritten for clarity, grammar,
and consistency. Their intended meaning and constraints have been
preserved. No technical implementation decisions have been treated as
confirmed unless explicitly stated by the user.

------------------------------------------------------------------------

## Part 1 --- Product Identity and Vision

### 1. What kind of assistant are you trying to build?

**Answer:**

A combination of a traditional personal assistant, a companion-like
assistant, an autonomous executive assistant, and a personal operating
system.

The assistant should manage my schedule, understand my preferences,
monitor my activities, identify things I have skipped, remind me about
them, and take actions when authorised. It should also maintain an
overall understanding of what has been happening across my workflow.

### 2. Do you have a name for the assistant?

**Answer:**

I initially considered the name **JARVIS**, but it is already commonly
used. I am open to brainstorming and choosing a different name.

### 3. Who will use the assistant?

**Answer:**

Initially, it will be for my personal use only.

Multi-user support may be useful in the future, but it is not an
immediate requirement. The longer-term idea is that another person could
obtain the code, customise it, and configure it for their own use. For
now, development should focus on a single-user setup.

### 4. What should the assistant ultimately be capable of doing?

**Answer:**

It should understand my current workflow and keep track of assignments,
deadlines, schedules, and tasks that require time and attention.

I should be able to configure recurring tasks that the assistant
performs at specified times or frequencies without requiring me to ask
it each time. It should also handle tasks that I initiate on demand.

It should notify me when necessary, based on a task's importance, value,
and urgency. The overall objective is for it to manage and monitor my
workflow proactively rather than waiting for individual instructions.

------------------------------------------------------------------------

## Part 2 --- Responsibilities and Scope

### 5. Which areas of your life should the assistant manage?

**Answer:**

The assistant should support:

-   Calendar and scheduling.
-   Tasks and projects.
-   Reminders.
-   Emails and communication.
-   Meetings.
-   Academic responsibilities.
-   Professional activities.
-   Personal responsibilities.
-   Health and habits.
-   Finance-related information.
-   Computer and development workflows.

### 6. Are there any other responsibilities that should be included?

**Answer:**

There are no additional responsibilities beyond the areas listed above
at this stage. Other responsibilities can be considered and added later
if needed.

### 7. Should the assistant maintain a unified understanding across these responsibilities?

**Answer:**

Yes. A unified view is necessary.

The assistant should understand how different responsibilities affect
one another. For example, two individually important tasks cannot both
be treated as the highest priority if they are scheduled at the same
time. It must consider the current context and priorities across all
areas before recommending a schedule.

------------------------------------------------------------------------

## Part 3 --- Intelligence, Autonomy, and Memory

### 8. How autonomous should the assistant be?

**Answer:**

I want a high level of autonomy, corresponding to Levels 4 and 5 in the
proposed autonomy scale.

It should proactively monitor information, identify relevant situations,
analyse them, prepare recommendations, and initiate appropriate
workflows rather than only responding to direct commands.

### 9. Should it make decisions independently when it detects conflicts?

**Answer:**

It should not make consequential decisions independently.

If it detects two overlapping commitments, it should notify me, identify
possible alternatives, and suggest a solution. It should also provide an
**Other** option so I can give it a different instruction or solution if
I have one in mind.

### 10. Should the assistant initiate conversations?

**Answer:**

Yes. It should be intelligent enough to initiate conversations when
something requires my attention, rather than waiting for me to start
every interaction.

### 11. Should it understand natural-language instructions?

**Answer:**

Yes. Natural-language interaction is essential.

I should not have to write code every time I want to change a task,
schedule, preference, or instruction. Modifications and confirmations
should normally happen through natural language, and the assistant
should understand and execute them. I can use code when necessary, but
it should not be the normal interaction method.

### 12. How should long-term memory work?

**Answer:**

Long-term memory should be selective and based on the use case.

I may explicitly ask the assistant to store something in long-term
memory. Alternatively, if it notices a recurring pattern, it may
identify that pattern as something worth remembering. Otherwise, it
should avoid storing information unnecessarily.

------------------------------------------------------------------------

## Part 4 --- Reminders and Notification Behaviour

### 12. How should reminders be scheduled?

**Answer:**

Reminders should be scheduled according to my actual schedule and the
requirements of the relevant task. Their timing should depend on when a
reminder is useful and when I am likely to be able to act on it.

### 12. Should notifications be delivered immediately?

**Answer:**

Not necessarily. The assistant should consider my current context before
delivering a notification.

For example:

-   If I am attending a college lecture, non-urgent notifications should
    be scheduled for an appropriate gap between lectures.
-   If I am in a practical session, the assistant should consider
    whether I am online or actively using my phone. If I am not
    available, it should wait until I open or use my phone.
-   If I am actively working and available, it can deliver the
    notification immediately.

### 12. Should notifications have different priority levels?

**Answer:**

Yes. Notifications must have priorities so the assistant can determine
which notifications may bypass normal deferral rules and which should
wait.

### 12. Which devices and notification channels should be supported?

**Answer:**

I currently use a Windows 11 laptop and an Android 16 phone.

I want an application with Android push notifications, Windows desktop
notifications, and a unified dashboard. When I am working on my PC and
not at college, the assistant should also be able to make voice
announcements.

It should have access to my location and use it to understand my
context. If it cannot identify a location or determine what a place
represents, it should ask me to label it.

### 12. Should notifications support actions?

**Answer:**

Yes. Notifications should support actions so I can respond directly
instead of always opening the application.

### 12. Should notification interactions synchronise across devices?

**Answer:**

Yes. The phone and desktop should support synchronous, two-way
communication. An action taken on one device should be reflected on the
other.

------------------------------------------------------------------------

## Part 5 --- Devices, Connectivity, and Deployment

### 12. Which devices are in scope?

**Answer:**

The current scope is:

-   Windows 11 laptop.
-   Android 16 phone.

iPhone and Mac support are out of scope for now.

### 12. Where should the assistant run, and where should personal data be stored?

**Answer:**

The assistant should run entirely on my laptop as far as possible.

My reasons are privacy and security: I do not want my personal history
or data exposed through a cloud-hosted service. I also want to avoid the
exposure associated with operating a large public-facing server,
including DDoS attacks and other cyberattacks.

Only the necessary communication services or libraries, such as
Tailscale, ntfy, or similar tools, should require online access. They
should support synchronisation and communication without requiring the
assistant's core processing and personal data to move to the cloud.

### 12. Should the assistant continue to work with the phone when the laptop is not directly connected to it?

**Answer:**

Yes. It should be able to communicate with my phone, retrieve or receive
relevant information from it, display notifications, and support similar
cross-device workflows.

### 12. Should remote interaction be supported?

**Answer:**

Yes. I should be able to interact with the assistant remotely.

### 12. What should happen during temporary connectivity loss?

**Answer:**

The assistant should support offline operation for a limited period of
approximately 5--10 minutes. This is intended for short interruptions,
not extended offline operation.

------------------------------------------------------------------------

## Part 6 --- Integrations and External Services

### 12. Which integrations should eventually be supported?

**Answer:**

The planned integrations are:

-   Google Calendar.
-   Google Tasks.
-   Gmail.
-   WhatsApp.
-   Telegram.
-   Discord.
-   GitHub.
-   Google Drive.
-   Zoom.
-   Google Meet.
-   Windows notifications.
-   Android notifications.

These are the integrations currently in scope. Additional integrations
can be considered later.

### 12. Should the assistant extract useful information from connected services?

**Answer:**

Yes. It should be intelligent enough to identify relevant information
from connected services and use it to maintain its unified understanding
of my workflow.

This includes identifying tasks, commitments, deadlines, and other
information that should affect my schedule or require attention.

### 12. What should email management eventually include?

**Answer:**

The assistant should monitor every email in the email accounts that I
explicitly approve for monitoring.

It should:

-   Read emails from approved accounts.
-   Identify important messages.
-   Extract deadlines and commitments.
-   Draft responses.
-   Follow up on unanswered messages.
-   Summarise what each relevant email is about.
-   Explain what it has drafted or proposes to do before sending
    anything.

It must present the relevant summary or draft to me before sending an
email.

### 12. Should the assistant synchronise with existing calendars and task managers?

**Answer:**

Yes, it can synchronise with existing calendars and task managers.

At present, I do not use a dedicated task manager or calendar system
beyond Google Calendar, which currently contains birthdays and
anniversaries. Those existing calendar entries should be preserved.

------------------------------------------------------------------------

## Part 7 --- User Interface and Interaction

### 12. What should the primary user interface look like?

**Answer:**

The UI has not been decided yet. It should be explored and designed as
part of the project.

### 12. What should the main dashboard display?

**Answer:**

I envision a dashboard resembling a whiteboard.

-   Upcoming meetings should appear on one side when that information is
    relevant.
-   Today's agenda should occupy the centre and use a larger font than
    secondary information.
-   The main screen should display widgets or sections only when they
    contain relevant information.
-   Empty or irrelevant widgets should not take up space on the main
    screen.
-   Other sections should remain accessible through navigation or
    switching between views.

The dashboard should prioritise useful information rather than
displaying every possible widget at all times.

### 12. Should voice interaction be supported?

**Answer:**

Yes. Voice interaction is a priority and should be the primary
interaction method, with chat available as an alternative.

Typing can be tedious, so the assistant should support speech-to-text
and continuous listening.

### 12. What personality should the assistant have?

**Answer:**

Its personality should be similar in functional style to Tony Stark's
JARVIS: concise, direct, accountable, highly proactive, and
approachable.

It should communicate clearly without unnecessary verbosity.

------------------------------------------------------------------------

## Part 8 --- Security, Permissions, and Privacy

### 12. What information should the assistant be allowed to access?

**Answer:**

The assistant may access:

-   Calendar information.
-   Approved email accounts.
-   Local files.

It will run on my desktop and use locally hosted models through Ollama
wherever possible.

### 12. Which actions require explicit permission?

**Answer:**

The following actions must require explicit permission:

-   Sending an email.
-   Deleting a calendar event.
-   Rescheduling meetings.
-   Sharing documents.
-   Sending messages.
-   Modifying files.
-   Making purchases or payments.

The assistant will not have access to my bank accounts or UPI IDs. It
must not add items to a cart or perform similar purchase-related actions
unless I explicitly ask it to.

### 12. Should the assistant maintain an audit log?

**Answer:**

Yes. It must maintain an audit log.

The log should record:

-   What happened.
-   When it happened.
-   Why it happened.
-   Who or what initiated it.
-   What data was accessed.
-   What actions were performed.

It should generate weekly and monthly reports. Older audit information
can then be compressed, while retaining the ability to retrieve relevant
history.

### 12. What should happen when an operation fails?

**Answer:**

The assistant should notify me whenever an operation fails. Failures
should not be silently ignored.

### 12. What is the preferred approach to data processing?

**Answer:**

I want local-first processing wherever possible, primarily for data
security and privacy.

------------------------------------------------------------------------

## Part 9 --- Technical Environment and Constraints

### 12. What hardware should the assistant run on?

**Answer:**

My existing ASUS TUF laptop.

### 12. Which AI models should be used?

**Answer:**

Models should be sourced through Ollama so they can run locally.

### 12. Should basic tasks depend on an LLM?

**Answer:**

No. Basic tasks should be executable through deterministic application
logic when I issue a command. The system should not depend on an LLM for
every operation.

### 12. What is the infrastructure budget?

**Answer:**

The preference is for a completely free solution. However, I am flexible
if a paid component provides functionality that genuinely justifies its
cost, considering that I am a student.

### 12. What level of technical complexity is acceptable?

**Answer:**

An advanced implementation is acceptable. I am willing to work with a
sophisticated architecture if it provides the required functionality and
reliability.

------------------------------------------------------------------------

## Part 10 --- Existing OpenJarvis Setup

### 12. What is the current state of OpenJarvis?

**Answer:**

I have cloned the OpenJarvis project locally.

### 12. Have you already used or configured its features?

**Answer:**

I have not used any of its features yet. I have only studied the
codebase.

### 12. Have you already discussed the project with a coding agent?

**Answer:**

Yes. I have already had some discussions with the coding agent. However,
with the complete requirements now available, I want the agent to
reassess the project, inspect the existing implementation, identify what
is needed, and ask me for review.

### 12. Is the coding agent allowed to modify OpenJarvis?

**Answer:**

Yes. It is a local clone, and modifying the code is part of the intended
development process.

### 12. Have you customised the cloned repository?

**Answer:**

Yes. I cloned the project locally and removed files that I considered
unnecessary.

------------------------------------------------------------------------

## Part 11 --- MVP and Development Priorities

### 12. What should determine the scope of the first MVP?

**Answer:**

The MVP should be determined by the available resources and the system's
ability to understand natural-language instructions and process them
reliably.

The initial functional requirements are:

-   Maintain tasks and reminders.
-   Integrate Google Calendar.
-   Generate daily briefings.
-   Send notifications to the laptop and phone.
-   Remember ongoing projects.
-   Proactively identify upcoming deadlines.

### 12. Which capabilities are the highest priority?

**Answer:**

The highest priorities are:

1.  Voice-first interaction, with chat as an alternative.
2.  Email and schedule automation.
3.  Basic task management.

### 12. Which integrations can be postponed?

**Answer:**

WhatsApp and similar third-party integrations are not required for the
MVP. Google integration is required.

### 12. What development methodology should be followed?

**Answer:**

Development should follow spiral sprint rounds.

The project should begin with a basic, usable MVP and then improve
through incremental updates. Each round should build on the previous one
rather than attempting to implement the entire system at once.

### 12. What would be an example of a high-value real-world workflow?

**Answer:**

One example is monitoring my college Training and Placement Office (TPO)
portal.

I want the assistant to:

-   Ask me for the 2FA code when authentication requires it.
-   Check for new and updated recruitment drives.
-   Identify relevant opportunities.
-   Help schedule my college workflow and assignments.
-   Manage the related tasks and deadlines.

It should perform these operations efficiently, without introducing
unnecessary lag or taking substantially more time than a human
performing the same workflow.

------------------------------------------------------------------------

## Part 12 --- Expected Behaviour in Specific Scenarios

### 12. If the assistant identifies a new commitment, should it offer to schedule it?

**Answer:**

Yes. It should proactively offer to schedule the commitment.

However, it should consider whether the task is sufficiently important
to require immediate attention or whether it can wait until I next log
in to the software.

### 12. What should happen when the assistant detects a schedule conflict?

**Answer:**

It should detect the conflict, identify available alternatives, and
suggest a solution.

It should explain the conflict rather than silently changing the
schedule.

### 12. How should dismissed or deferred reminders be handled?

**Answer:**

If I simply dismiss a notification without taking an action, the
assistant should follow up later.

If I perform an explicit action, such as marking the task complete,
deferring it by a specified amount of time, or choosing another action,
the assistant should follow that instruction.

### 12. What should happen when a new event affects existing tasks?

**Answer:**

The assistant should independently identify the affected tasks and
schedule, determine what needs to change, prepare a proposed solution,
inform me about it, and ask whether I approve it or want to make
changes.

It should be proactive in preparing the solution, but should not apply
consequential changes without approval.

### 12. What should the daily briefing contain?

**Answer:**

A daily briefing is sufficient for the initial version. More elaborate
briefing functionality is not currently required.

### 12. What should happen if the laptop is unavailable when a meeting reminder is due?

**Answer:**

The reminder should still be sent to my phone. I may be able to join the
meeting directly from my phone.

### 12. How should the assistant handle tasks that are repeatedly postponed?

**Answer:**

If I keep postponing a task indefinitely, the assistant should ask
whether the task is still relevant or whether I want to schedule it for
a later time.

### 12. Should the assistant proactively suggest improvements to time management?

**Answer:**

Yes. This is an important part of the system's purpose.

It should identify opportunities to optimise my time and help me plan
ahead when new commitments or unexpected events arise.

------------------------------------------------------------------------

## Consolidated Product Summary

The intended product is a **local-first, voice-first, proactive AI
Personal Assistant** for Windows 11 and Android 16.

It should maintain a unified understanding of my tasks, schedule,
deadlines, communications, projects, and activities. It should monitor
approved sources on a recurring basis, identify important changes,
detect conflicts, and proactively suggest actions.

The assistant should use local models through Ollama wherever possible.
Deterministic operations such as scheduling, reminders, and basic task
management should not depend on an LLM.

It should communicate through voice, chat, desktop notifications,
Android push notifications, and a unified dashboard. Notifications
should account for priority, schedule, availability, and context.

The assistant may independently analyse information and prepare
recommendations, but consequential actions must require explicit
approval. It must maintain an audit log and notify me when operations
fail.

The first MVP should focus on natural-language task management,
reminders, Google Calendar, daily briefings, cross-device notifications,
ongoing-project memory, and proactive deadline identification.
Additional integrations and capabilities should be added through
incremental development rounds.

**Important implementation principle:** The coding agent should inspect
the existing OpenJarvis repository and determine what can be reused
before proposing major changes. The requirements in this document
describe the desired product behaviour; they do not prescribe a
particular implementation or technology stack.
