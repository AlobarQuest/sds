# Every sentence a client reads in Change Manager, by page

For one approval as a set. The sentences marked (new) are new or changed here; the rest are as they
were. The code is the source, and this list was made from it. Values are shown as `<name>` or made up.

## Every page

- Change Manager
- Sign in
- Sign out
- Back to your works

## Home, in its order

- Sign in to see your works and answer what's waiting for you.
- Your works
- Works waiting for your answer
- Waiting for your answer.
- (new) Onboarding waiting for your answer
- (new) Credentials that are exposed, which SDS can't rotate
- (new) Credentials that were exposed, and are marked as rotated
- (new) was exposed.
- (new) is exposed, so someone else may know it. SDS can't replace it. Get a new one from the service it belongs to, which is called rotating it, then mark it rotated here. Until you do, SDS raises it again at an interval, and stops nothing.
- for the member
- Times raised
- Mark it rotated
- Marked rotated by
- (new) is exposed, so someone else may know it. It's one of SDS's own for you, and only App Wardens can rotate it, which means replacing it with a new one. App Wardens is told each time this is raised. Mark it rotated here once App Wardens says it is. Until then, SDS raises it again at an interval, and stops nothing.
- (new) Onboarding you've answered
- All your works, newest first
- You have no works.
- No work on this page could be listed.
- Page
- of
- Newer works
- Older works
- Works that couldn't be read
- (new) One work isn't shown.
- Its history couldn't be read.
- How it started couldn't be read.
- It can't be shown here.
- It couldn't be read.
- (new) It can't be opened as a page, because of the characters in its name.
- your instance of SDS

## A work's title

- (new) Request for <member>: <the client's own words, cut at about 100 characters>
- (new) Update <dependency> from <version> to <version> on <member>
- (new) Patch <dependency> from <version> to <version> on <member>
- (new) Update a dependency of <member>, <day>
- (new) Update a dependency to a new major version on <member>, <day>
- (new) Patch a security problem in <member>, <day>
- (new) Restart the app of <member>, <day>
- (new) Back up the databases of <member>, <day>
- (new) Replace SDS's own secret <name>, <day>
- (new) Work on <member>, <day>

## A work's page: where it stands

- Where it stands
- (new) This release failed its health check, so SDS put the app back. It runs the version from before this change.
- (new) The app's own code doesn't have this step back yet. SDS releases nothing else for this app until it does, or until the Warden allows this change to be tried again.
- (new) When this work was closed, its change was in the app's code but not live.
- (new) SDS couldn't check whether this work's change was in the app's code when the work was closed, so it may be there but not live.
- (new) When this work was closed, these settings had a new value that the running app didn't use yet:
- (new) SDS couldn't check whether this work had changed a setting when the work was closed, so one may have a new value that the running app doesn't use yet.
- (new) SDS hasn't started on it yet.
- (new) This work is at
- (new) This work ended at
- (new) This is round
- (new) A round is one try at making the change.
- (new) SDS stopped this work, because something went wrong, and raised it to the Warden.
- (new) This work was cancelled, so SDS starts no release of it.
- (new) The Warden closed this work, so SDS starts no release of it.
- (new) This work has ended, and nothing is left for SDS to do.
- (new) This work hasn't ended.
- (new) SDS may still have last steps to do for it.
- (new) The latest news:
- (new) the commit the app runs
- (new) Its name in the record:
- (new) Intake, where SDS takes work in
- (new) Propose, where SDS writes down what exactly would change
- (new) Decide, where the change is approved or refused
- (new) Make, where SDS makes the change without putting it live
- (new) Verify, where SDS checks the change before it goes live
- (new) Release, where the change goes live
- (new) Watch and report, where SDS watches that the app still works after the change
- (new) a stage this page has no words for

## A work's page: accept, answer, cancel

- Is this what you asked for?
- (new) The change is made and checked, and it isn't live yet. Accept it if the result is what you asked for. If you don't accept it, the work ends.
- Accept
- Don't accept
- (new) You've already said whether this result is what you asked for.
- (new) SDS couldn't check whether you can accept this work now.
- Your answer
- Approve
- Refuse
- Reason (optional)
- Send your answer
- SDS hasn't asked you to answer this version.
- This work isn't waiting for a decision.
- This work has its decision already.
- This version wasn't answered in time, so it expired and the work ended.
- This work is finished.
- This work is stopped.
- This work is cancelled.
- This version isn't one SDS asked about.
- This version has your answer already.
- (new) SDS couldn't check whether you can answer this version now.
- This version can't be answered now.
- Cancel this work
- The work ends, and SDS releases nothing for it after that. You can cancel until its release starts. To try again, send a new request.
- Yes, cancel this work
- Cancel the work

## A work's page: a proposal version

- Proposal versions
- Proposal version
- No proposal version yet.
- What you asked for
- What would change
- What it may touch
- Client
- Member
- What you'll see
- (new) What stops working, as you asked
- (new) What's left for later
- Kind of change
- (new) Dependency, a piece of outside code the app uses
- (new) Published security problems it fixes
- Settings it sets
- (new) What this change is for
- (new) Work you asked for
- (new) new value:
- (new) Versions with the problem:
- (new) An answer to this version covers exactly what's shown here, and no other version.
- Fingerprint
- (new) A fingerprint is a code worked out from the content. If anything in the content changes, so does the code, so an approval can't cover anything else.
- (new) Everything in it, exactly as SDS stored it:
- (new) Technical detail
- (new) The file <name>
- (new) The setting <name>
- (new) The database <name>
- (new) SDS's own secret <name>
- (new) The app <name>
- (new) this proposal gives it no new value
- (new) Yes / No / None
- (new) An update of a dependency within its major version
- (new) An update of a dependency to a new major version
- (new) A patch for a security problem
- (new) A new value for one of SDS's own secrets
- (new) A restart of its app, which is down
- (new) A backup of its databases

## A work's page: what happened, one sentence for each kind of entry

- What happened
- Nothing yet.
- (new) SDS moved the work to Intake, where SDS takes work in.
- (new) You asked for this work: “a request: "é", 😀, \, and a second line”
- (new) SDS found that member-1, 😀 needs kind-made-up.
- (new) SDS started work to give SDS's own secret change_manager_credential a new value, because it's old enough to be replaced.
- (new) SDS reported that the credential model_secret is exposed, so someone else may know it.
- (new) SDS told you and the Warden about the exposed credential. This is time 2.
- (new) You marked the exposed credential as replaced with a new one.
- (new) SDS backed up its own record.
- (new) The Warden deleted a piece of work from the record.
- (new) Nothing was needed at Intake.
- (new) SDS couldn't use an AI model's draft of the proposal, on try number 1.
- (new) An AI model split proposal version 1 into 2 tasks.
- (new) An AI model wrote proposal version 1.
- (new) The Warden wrote proposal version 2.
- (new) SDS wrote proposal version 3.
- (new) The proposal is written.
- (new) You refused proposal version 1. Your reason: “not now: "é", 😀, \, and a second line”
- (new) You approved proposal version 2.
- (new) SDS noted a reminder that proposal version 1 waits for your answer.
- (new) Proposal version 1 wasn't answered in time, so SDS ended the work. Nothing was changed.
- (new) SDS asked you for an answer at Make.
- (new) You answered SDS. The technical detail holds the answer.
- (new) SDS asked an AI model for help at Make.
- (new) An AI model answered SDS. The technical detail holds the answer.
- (new) SDS asked one of its modules for a step at Make.
- (new) SDS got an answer from one of its modules. The technical detail holds the answer.
- (new) SDS asked for a step at Make to be done by hand.
- (new) The Warden answered SDS. The technical detail holds the answer.
- (new) SDS started to send a message to an AI model.
- (new) SDS finished sending a message to an AI model, and noted what it cost.
- (new) SDS made the change. It isn't live yet.
- (new) The temporary space where SDS made the change may still be there, since SDS couldn't check that it was removed. It's removed when its time runs out.
- (new) The change didn't pass SDS's checks, so it didn't go live.
- (new) You accepted the result, so SDS can put it live.
- (new) SDS's own check accepted the result, since the change was approved in advance.
- (new) SDS made the change again, and its own check accepted it as the same change you accepted in round 2.
- (new) You didn't accept the result, so the work ends. Your reason: “not what we asked: "é", 😀, \, and a second line”
- (new) SDS found that the request asks for something SDS doesn't offer, so it went to the Warden.
- (new) You cancelled the work. The technical detail says what SDS had done by then.
- (new) The Warden closed the work.
- (new) SDS asked one of its modules for a step at Release.
- (new) The work is stuck at Release, because a step didn't go through. SDS raised it to the Warden.
- (new) The Warden told SDS to go on with the work at Release.
- (new) The work is stuck at Make, because a step didn't go through. SDS raised it to the Warden.
- (new) The Warden told SDS to go on with the work at Make.
- (new) SDS asked one of its modules for a step at Watch and report.
- (new) The work is stuck at Watch and report, because a step didn't go through. SDS raised it to the Warden.
- (new) The Warden told SDS to go on with the work at Watch and report.
- (new) The app failed its health check after the release, so SDS put back the version from before. SDS holds this change: it doesn't try it again until the Warden allows it.
- (new) The app failed its health check after the release. SDS couldn't put the version from before back, because the release changed a setting, so the app still runs this release. The work waits for the Warden.
- (new) The Warden lifted the hold on this change.
- (new) SDS stopped the work at Watch and report, because something went wrong, and raised it to the Warden.
- (new) The Warden closed the work for good, so SDS does no more for it. The technical detail says what SDS had done by then.
- (new) SDS took the work in.
- (new) Intake didn't go through.
- (new) Propose didn't go through.
- (new) Nothing was needed at Propose.
- (new) The change is approved. The technical detail holds what approved it.
- (new) Decide didn't go through.
- (new) Nothing was approved, so nothing was changed. The technical detail says why.
- (new) SDS finished Make. Nothing is live yet.
- (new) SDS couldn't make the change.
- (new) Nothing was needed at Make.
- (new) The change passed SDS's checks.
- (new) Nothing was needed at Verify.
- (new) SDS finished Release. The technical detail says what it did, and whether anything went live.
- (new) The release didn't go through.
- (new) Nothing was needed at Release.
- (new) SDS finished Watch and report, the last stage.
- (new) Watch and report didn't go through.
- (new) Nothing was needed at Watch and report.
- (new) You approved the change, so SDS can make it.
- (new) One of your directives, a decision made ahead of time, approved the change.
- (new) A house rule, App Wardens' decision in advance for every member, approved the change.
- (new) SDS doesn't take change requests yet, so the work ends and nothing was changed.
- (new) Your version limit stops this update, so the work ends and nothing was changed.
- (new) This update is held, because the app failed its health check after an earlier try. The work ends and nothing was changed.
- (new) The proposal is written. This security patch goes past your version limit, which doesn't stop one.
- (new) The proposal is written. The secret is exposed, so SDS gives it a new value at once.
- (new) The app already used the approved version, so nothing had to change.
- (new) The app changed after the proposal was written, so the proposal is out of date and the work ends.
- (new) The change passed SDS's checks, and it's the same as the one you accepted before.
- (new) The change passed SDS's checks, and it's different from the one you accepted before.
- (new) The change passed SDS's checks, but SDS couldn't check whether it's the same as the one you accepted before.
- (new) The app's code changed while SDS was working, so this release didn't go through.
- (new) The new value didn't pass a check, so SDS put the old one back.
- (new) SDS started work to give SDS's own secret <name> a new value, because it's exposed, so someone else may know it.
- (new) SDS started work to give SDS's own secret <name> a new value, because it's old enough to be replaced.
- (new) SDS found that the request is too big for one piece of work, so it went to the Warden.
- (new) SDS found that the request is too vague to act on, so it went to the Warden.
- (new) The temporary space where SDS made the change couldn't be removed. It's removed when its time runs out.
- (new) SDS asked its GitHub module, which works with the app's code, for a step at Make.
- (new) SDS asked its health module, which checks that the app answers, for a step at Make.
- (new) SDS asked its module that reads which version the app runs for a step at Make.
- (new) SDS asked its secret store module, which has the access to run the app, for a step at Make.
- (new) SDS asked its toolchain module, which works with the app's dependencies, for a step at Make.
- (new) SDS asked its module that has an AI model write the change for a step at Make.
- (new) The Warden closed the work. The technical detail says what SDS had done by then.
- (new) An AI model drafted the proposal, on try number 1.
- (new) SDS added something to the record that this page has no words for.

## An onboarding's page

- Onboarding
- (new) SDS asks you to approve this member's footprint, which is everything it needs in order to run, and the list of what's missing. Nothing here takes effect until you approve both. If you approved an onboarding for this member before, that one stays in force until then, and if you refuse this one.
- (new) Its footprint: everything it needs in order to run
- (new) It replaces the onboarding you approved before.
- (new) Fingerprint of the onboarding it replaces
- (new) An answer covers exactly what's shown here, and no other onboarding.
- What's created once you approve
- Nothing is created.
- Database
- (new) from the branch of its code called
- (new) answering on port
- with at most
- (new) of a processor's time and
- MiB of memory.
- SDS couldn't read
- (new) it answered with the code
- What's missing
- Nothing is missing.
- Each feature's readiness
- No feature's readiness was checked.
- It's on once you approve.
- It's on once SDS has taken the app over. Until then, it stays as it is now.
- It's off.
- Not backed up, since SDS didn't create it and hasn't taken it over
- Not backed up once SDS has taken the app over, since its backup isn't proven to restore
- (new) The answer is from
- Its GitHub repository
- Its repository on the hosting side
- (new) It uses npm, a public source of code
- Commands SDS may run
- Its databases
- Where it runs
- (new) Its migrations, which change how its databases are laid out
- The app SDS would take over
- (new) This app already runs. If you approve, you let SDS take it over, which means that SDS runs it from then on. Nothing has changed yet, and the app's data stays where it is.
- An app or a database listed here as one that exists is one SDS would take over.
- SDS's backups are of the app's databases alone. They don't cover its storage, such as uploaded files.
- The app
- Where its code comes from
- Its domains
- Its settings, by name only
- Its storage
- Its databases SDS would take over
- Other databases its settings point to, which SDS wouldn't take
- (new) the hosting knows it by the id
- Volume
- File
- Folder
- which the app sees at
- on the server at
- Version
- Its backup was restored in a test, and every table had all its rows.
- Its backup failed a test restore:
- Whether its backup restores couldn't be checked:
- named by
- Couldn't be checked
- Couldn't be checked, since the app's settings couldn't be read.
- Which database these settings point to, if any, couldn't be checked
- It doesn't deploy.
- App
- (new) It says which version it runs at
- (new) It says whether it works at
- Command
- in
- on
- Onboarding creates it.
- It's added outside SDS.
- Ready
- Not ready
- You approved this onboarding.
- You refused this onboarding.

## Directives and version limits

- Directives and version limits
- (new) A directive is a decision you make once: it approves a kind of change in advance. While it's on for a member, SDS makes each change of that kind without asking you first, once it passes the member's checks. Work you ask for yourself still waits for your answer.
- Turning a directive off doesn't undo what's already approved: a change it approved before then goes on. From then on, SDS asks you.
- (new) A dependency is a piece of outside code that an app uses. A version limit keeps one dependency of a member below the version you choose: SDS proposes no routine update to that version or a later one. A security patch still applies, even past a version limit, and SDS tells you when it goes past yours.
- No member is onboarded yet, so there's nothing to set.
- Directives
- (new) Dependency updates within a major version, such as from 2.3.1 to 2.4.0 and never to 3.0.0. This includes updates of a dependency below 1.0, such as from 0.2 to 0.3, which may change how it behaves
- (new) Dependency updates to a new major version, such as from 2.3.1 to 3.0.0, which may change how it behaves
- On
- Off
- Turn it on
- Turn it off
- SDS no longer offers this one. Once it's off, you can't turn it on again.
- Version limits
- No version limit has been set.
- stays below
- has no version limit now. The one it had was removed
- Set a version limit for another dependency
- Dependency, by its name in npm
- Stay below this version, such as 6.0.0
- Set the limit
- Remove the limit
- Times changed:
- House rules
- App Wardens switched off house rule 4 for this member: SDS doesn't restart its app when it's down. It still reports it.
- App Wardens switched off house rule 5 for this member: SDS doesn't back it up nightly.
- App Wardens switched off this house rule for this member:
- None is switched off in this member's record.
- App Wardens can also turn house rule 4 or 5 off for a member in the settings of the client's instance, which this page doesn't show.
- This member's directives, version limits, and house rules couldn't be checked. Try again in a few minutes.
- The directives, version limits, and house rules couldn't be checked. Try again in a few minutes.
- SDS couldn't tell whether your change was recorded. Open the directives and version limits again to see what's set now.
- That member isn't one of yours, so nothing was recorded.
- Back to the directives and version limits
- This dependency already has a version limit on the page, or had one, so nothing was recorded. Look at the page again, see what's set now, and change it there.

## After a form that wasn't taken, and what couldn't be read or found

- You aren't signed in, or your sign-in has ended.
- Your sign-in wasn't accepted, so it has ended.
- Your works couldn't be read. Try again in a few minutes.
- Nothing was recorded this time.
- SDS couldn't tell whether your answer was recorded. Open the page you answered from again to see whether it's there.
- There's no such work among yours.
- There's no such proposal version for this work.
- This version changed after you saw it, so your answer wasn't sent. Read it again and answer.
- This request didn't come from Change Manager's own pages.
- That wasn't an answer form, so nothing was sent.
- That answer is too long, so nothing was sent.
- There's no such page of works.
- This work couldn't be read.
- The work moved on after you saw it, so nothing was sent. Read it again.
- There's no onboarding waiting for that member.
- This onboarding changed after you saw it, so your answer wasn't sent. Read it again and answer.
- There's no exposed credential by that name.
- Tick the box to confirm, then send it again. Nothing was sent.
- SDS couldn't tell whether this was recorded. Open the work to see where it stands.
- (new) SDS refused this, so nothing was recorded.
- Your sign-in wasn't accepted. Sign in again.
- Your reason holds something the record can't keep, so nothing was recorded.
- Your reason has the shape of a secret, so nothing was recorded. Answer again without it.
- That work isn't one of yours.
- That wasn't a whole answer, so nothing was recorded.
- This version changed after you saw it. Read it again and answer.
- This version has an answer already.
- This work can't be accepted now, so nothing was recorded.
- This onboarding changed after you saw it. Read it again and answer.
- This onboarding has an answer already.
- (new) Someone else already marked this credential as rotated.
- (new) SDS refused this, so nothing was recorded.
- What you wrote holds something the record can't keep, so nothing was recorded.
- What you wrote has the shape of a secret, so nothing was recorded.
- That wasn't a whole change, so nothing was recorded.
- SDS doesn't offer a directive for that, so nothing was recorded.
- That isn't a dependency's name as npm writes one, so nothing was recorded.
- The version to stay below has to be three numbers, such as 6.0.0, so nothing was recorded.
- This was changed after you opened the page, so nothing was recorded. Look at the page again, see what's set now, and choose again.
- This work can't be cancelled now. Open it again to see why.
- This work can't be closed now. Open it again to see why.
- This work can't be retried now. Open it again to see why.
- This work has no hold to lift now. Open it again to see why.

## A proposal's own words, stored with it, for new versions only (`$name` is a value)


a newer release of an npm dependency, a dependency update within its major version:

- (new) Update $dependency, a piece of outside code the app gets from npm, from $locked to $latest.
- (new) The two files that say which version of $dependency the app uses move from $locked to $latest.
- (new) Nothing should change in how the app behaves: $latest is within the same major version of $dependency.
- (new) When the version it moves from is below 1.0: This update may change how the app behaves: $dependency is at $locked, and a dependency below version 1.0 can change anything in an update.

a newer release of an npm dependency, a dependency update to a new major version:

- (new) Update $dependency, a piece of outside code the app gets from npm, from $locked to $latest.
- (new) The two files that say which version of $dependency the app uses move from $locked to $latest.
- (new) This update may change how the app behaves: $latest is a new major version of $dependency.
- (new) When the version it moves from is below 1.0: This update may change how the app behaves: $dependency is at $locked, and a dependency below version 1.0 can change anything in an update.

a known vulnerability in an npm dependency, a security patch:

- (new) Patch $dependency, a piece of outside code the app gets from npm, from $installed to $fixed, which fixes the published security problems $advisories.
- (new) The two files that say which version of $dependency the app uses move from $installed to $fixed, the lowest published version without the problem, which is in versions $vulnerable.
- (new) House rule 7, which SDS follows for every member, applies this patch whatever your directives. If $fixed is a new major version of $dependency, it may change how the app behaves.
- (new) When the version it moves from is below 1.0: House rule 7, which SDS follows for every member, applies this patch whatever your directives. It may change how the app behaves: $dependency is at $installed, and a dependency below version 1.0 can change anything in an update.

a member's app down, a restart of a member's app that's down:

- Restart the app $app, which isn't answering its health check.
- The app $app is restarted, once, and its health check is read again after the restart. Nothing in its code or settings changes.
- House rule 4 restarts an app that's down by accident. The app $app may be unavailable for a short time while it restarts.

a member's backup due, a backup of a member's databases:

- Back up the member's databases: $databases.
- (new) Each of the databases $databases is copied, and the copy is stored off the server, in the client's own storage. Nothing in the member's app, code, settings, or data changes.
- (new) House rule 5 backs up each member at least nightly. The backup of $databases is stored with its time, its size, and a code that shows whether it was damaged; the app keeps running while it's taken.

a rotation of SDS's own secret, as before:

- SDS's own secret <name> is past its rotation age, so it's rotated.
- A new value for <name> is made and kept in a temporary secret. At Release it's placed where Change Manager reads it, checked at once, and swapped in; the old value is put back if a check fails. Once Change Manager has stayed healthy, the temporary secret is deleted.
- Change Manager keeps working throughout. The record shows the rotation, never a value.
- For the record's own password: A new value for <name> is made and kept in a temporary secret. At Release the landlord gives it to the instance's own role in its record, it's checked at once, and it's swapped in; the old value is put back if a check fails. Once the record still opens with the new value, the temporary secret is deleted.
- For the record's own password: SDS keeps working throughout. The record shows the rotation, never a value.
