# Moving an app to the landlord's build, and the way back

Every new app runs an image that [the landlord builds](landlord-migrations.md#which-apps-the-landlord-builds). An app
made before that, or [taken over](take-over.md), is built by Coolify. This moves such an app to the landlord's build. It
loses nothing of the app, and the app is served all the while.

Coolify can't change an application from its own build to an image. So the landlord makes the app a second application
in Coolify, hands the domains over to it, and then stops the first one and keeps it. Here they're **the old one** and
**the new one**. The app's database isn't touched: it's the same one, on the same network, with the same password.

The Warden runs the command (`src/sds/landlord/move_build.py`) on the server. No instance can start it, and nothing in it
deletes an application.

**It hasn't run on a real server.** What it expects of Coolify is from the source of 4.7.13. Move a test client's app
first, and go through [what a first run has to check](#what-a-first-run-has-to-check).

## Before it

- **An app that was taken over** is onboarded first: `sds-onboard --moved` compares the app's uuid, and this gives the
  app another one.
- **Look for background work in the app**, such as a timer, a queue's worker, or a poll of a mailbox. For some minutes
  both applications run, as in any deploy, but for longer, and each does that work. Most apps are made for it, since a
  deploy overlaps too. One that would send a message twice, or that holds the only connection to something, isn't: turn
  that work off for the move, by a variable of the app's own, set before it and set back after it.
- **Look for what names the app's container** from outside it. The new one has another uuid, so another container name.
- **Look for variables that the build uses**, such as an address that's written into the app's pages. Coolify adds an
  `ARG` of its own for each variable that's marked for the build, so a build step can read one that the Dockerfile doesn't
  name. The landlord's build gives none, and the move doesn't refuse for it: the app would be healthy, with the value
  missing. Step 2 below names them, and then goes straight on, so look in Coolify first. Write such a value into the
  Dockerfile, or have the app read it as it runs, and deploy that.
- **Choose a quiet time.** The build takes up to the landlord's limits, beside two copies of the app.
- **Tell whoever works on the app.** Until it's done, don't deploy, restart, or change either application in Coolify, and
  don't delete one.

## Moving it

On the server, as root:

```sh
docker exec -it <landlord> /app/.venv/bin/python -m sds.landlord.move_build move \
  --client <client> --app <the landlord's name for the app>
```

The name is the one in the landlord's record, `<state>/created/<client>.<name>.json`, such as `shop-web`. It isn't
Coolify's uuid. Keep `-it`: with it, Ctrl-C reaches the command.

1. **It checks everything**, and refuses with every reason at once. Nothing is changed yet.
2. **It says what it will do**, in the line `what the move to the landlord's build will do`: the commit, the domains, the
   name of the application it makes, and the one it stops. `variables_the_build_doesnt_get` names variables that Coolify
   gave its own build and the landlord's build won't get. The Dockerfile takes none of them as an `ARG`.
3. **It makes the new application**, named `<app> (built by the landlord)`, in the client's own project and network, with
   no domain. It gives it the old one's settings and variables, and reads them back.
4. **It builds the commit that runs now**, as a deploy does, starts the new one, and waits until it's healthy.
5. **It hands the domains over.** The new one gets them while the old one still has them, and is started again, so that
   both serve. Each address has to answer. Then the landlord's record names the new one, the old one is stopped, and each
   address has to answer again. If one doesn't within a minute, the old one is started again.
6. **It takes the domains from the old one**, and the record says `moved`.

The next deploy, migration, variable, or restart that the instance asks for reaches the new application.

**While it goes on, and while it rests half done,** a deploy, a migration, a variable, a placed secret, or a restart of
this app is couldn't check, and nothing of it is done. The instance's Release asks again. The client's share counts the
app twice. Other apps go on as they were.

## Reading the answer

The last line, `move to the landlord's build ended`, gives the answer.

| Answer | Exit code | What it means |
|---|---|---|
| `passed` | 0 | It's done. Run again, it says so and changes nothing |
| `failed` | 1 | `refused, and nothing is changed`: see [the refusals](#what-it-refuses-and-what-to-do). `it isn't done`: something has to be put right first, and `reason` says what |
| `couldn't check` | 3 | Something couldn't be read, didn't answer, or wasn't up in time |

**Whatever the answer, one of the two applications runs, and but for one case it serves.** The case: the other one is
stopped, the one that took over doesn't answer alone, and the run ends before it has started the other one again. That's
when the Warden's stop is set in that same minute, when the command is killed or interrupted, when Coolify fails that
start, or when someone changed the image's name of the new application and it's the one to start. **The app is down then, so run the same command again at once,** once the stop is clear and Coolify answers. It
starts the other one again, and ends as `failed`, with `with the other application stopped, …`.

After `failed` or `couldn't check`, put right what `reason`
says, and run the same command again: it goes on from where it was, and never makes a second new application. Or
[take the app back](#the-way-back), which works from anywhere. That holds while Coolify has both applications;
[when one was deleted](#when-an-application-was-deleted), one of the two commands still works. Don't leave it half done: nothing raises an alert for that
by itself, and the app's deploys wait for it.

To see where it stands, without changing anything:

```sh
docker exec -it <landlord> /app/.venv/bin/python -m sds.landlord.move_build show \
  --client <client> --app <the landlord's name for the app>
```

| `state` | What it means |
|---|---|
| `moving` | The move isn't done. Run `move` again, or `put-back` |
| `moved` | The landlord builds the app. The old application is stopped |
| `going_back` | The way back isn't done. Run `put-back` again, or `move` if the old application was deleted |
| `back` | Coolify builds the app. The new application is stopped, if there is one |

`old` and `new` are their uuids in Coolify. `stopping` names one whose stop was asked for and isn't known to be done.

| `reason` says | What to do |
|---|---|
| `the Warden's stop …` | The stop is set for the client, or couldn't be read. Once it's clear, run it again |
| `the landlord's build of the app failed: …` | Mend the Dockerfile, deploy the mended commit after [taking the app back](#the-way-back), and start again |
| `after … seconds, the app has no running container`, `… isn't healthy` | The new one didn't come up. Its logs are in Coolify. Both have the same variables, so look for what it can't do twice at once |
| `… has to be stopped to take over what changed` | A variable or a setting changed since the last run, and the application that should serve meanwhile isn't up. Start that one in Coolify, wait until it's healthy, and run it again |
| `the hosting names another image for the app than the landlord's own` | Someone changed the new application's image name in Coolify, and it isn't started, since it would run other code. Find out who and why, put back the name that `source` gives as `image` in `<state>/build-moves/<client>.<name>.json`, and run it again |
| `the app's health check is off in the hosting (health_check_enabled)` | Turn it on in Coolify, on the new application, and run it again |
| `the app's container gives no health, …` | The new application was started while its health check was off. Restart it in Coolify, and run it again |
| `after … seconds, … answered …` | An address didn't answer. While both serve, this can't tell which of the two it was |
| `with the other application stopped, …` | The one that took over doesn't answer alone. The other one is started again, and serves. Look at the first one's logs, and run it again or take the app back |
| `another resource holds a domain of the application's` | Something else in Coolify has one of the app's domains. Find out what it is |
| `Coolify didn't keep the application's domains` | Coolify ignores domains when the server's proxy is off |
| `variables that didn't come over as they are`, `the new application has variables that the old one doesn't` | Someone changed a variable meanwhile. Set it alike on both in Coolify, and run it again |
| `the app runs another commit than when its move began`, `the app's domains aren't those of when its move began` | Someone deployed it, or changed its domains, in Coolify. Take the app back, and start again |
| `the hosting doesn't have the old application, …`, `… the new application, …`, `the hosting has neither application …` | See [when an application was deleted](#when-an-application-was-deleted) |
| `… and it still runs: remove its container on the server` | The application was deleted in Coolify, and its container wasn't. Give it some minutes. If it's still there, find it with `docker ps --filter label=coolify.applicationUuid=<the uuid in reason>`, remove that container alone, and run it again |
| `Coolify answered …, and doesn't say whether it has the application` | Coolify is down, refuses the landlord's token, or gave another reply than its own. Nothing is changed. Put that right, and run it again |
| `the application in service, …, has no domain in the hosting` | Give it its domains back in Coolify, and run it again |
| `an ask of the app is under way` | A deploy or another ask of the app goes on. Run it again once it ends |
| `another … is running` | Another command that moves an app runs on this server. Run this one after it |
| `the record of a move to the landlord's build, …` | The record is damaged. Don't edit it, and change nothing in Coolify. Tell the Warden. Until it's mended no new client list can be put in place either |

## What it refuses, and what to do

Each is found before anything changes.

| `reason` says | What to do |
|---|---|
| `no app of the client's has the name`, `the landlord's list doesn't name the client` | Check the client and the name |
| `the landlord's list gives the app by hand` | The app has no record of the landlord's to switch. Take the app's line off the client list, and [take the app over](take-over.md), which makes one. That's for an app on Coolify's shared network. For any other, tell the Warden |
| `it isn't a member's app` | A Change Manager or a database isn't moved |
| `the landlord builds the app already` | There's nothing to do |
| `its create is unfinished` | The instance has to ask for the create again first |
| `the landlord … has no build limits set` | Set [the landlord's settings](landlord-migrations.md#the-landlords-settings) |
| `the app has storage of its own` | This can't move files. Move them out of the app first, into its database or a bucket, and take the storage out in Coolify |
| `settings that the new application wouldn't have: …` | Each is named as Coolify's API names it: previews, commands before or after a deployment, scheduled tasks, labels or run options of its own, and others. Take it out in Coolify if the app doesn't need it. If it does, the app stays with Coolify |
| `variables whose value the hosting hides` | A locked variable can't be read or unlocked. Delete it in Coolify, and set it again unlocked |
| `variables for the build alone`, `variables that the Dockerfile takes as an ARG` | The landlord's build gets no variable. Change the Dockerfile so that it needs none, or so that the app reads it as it runs |
| `the landlord can't build the app's Dockerfile` | It says which line needs BuildKit. Change that line, and deploy |
| `the app has no CPU limit or no memory limit`, `the app runs with other limits than the hosting gives it` | Set both in Coolify, and deploy |
| `the app's health check is off`, `the app isn't healthy now` | Turn it on in Coolify, deploy, and wait until it's healthy |
| `the app has … running containers here` | Wait for a deployment to end. With none running, start the app |
| `a deployment of the app is under way` | Wait until it ends |
| `the app has previews on`, `a push deploys the app` | Turn it off in Coolify |
| `… has a fixed name`, `… a fixed address`, `… other names on its network`, `… publishes a port of the server's` | Two can't have it at once. Take it out in Coolify, and deploy |
| `the app isn't on the client's own network for its apps alone` | An app on the shared network has to be [taken over](take-over.md) first |
| `the app is set to run in more than one place` | Take the other servers off it in Coolify |
| `one of the app's domains is served from another port` | The new one serves every domain from the app's first port. Give the domain no port in Coolify |
| `the app's container doesn't serve each of its domains` | The domains were changed since its last deploy. Deploy it |
| `the app's image doesn't say the one full commit it runs`, `the commit the app runs isn't on its branch` | Deploy a commit of its branch |
| `the app's repository isn't on the client's list`, `one of the app's domains isn't among the client's public names` | Check that it's the client's, and add it to the landlord's list |
| `the client's share has no room for a second copy` | Lower what else the client runs, or ask the Warden about the share |
| `its takeover's move, or the put-back of it, is under way` | Finish that first |
| `the hosting has an application named … that no move of the app made` | Find out in Coolify what it is |
| `its way back is under way` | Run `put-back` until it passes |
| `… couldn't be checked: …` | The rest says what couldn't be read. Run it again |

## The way back

```sh
docker exec -it <landlord> /app/.venv/bin/python -m sds.landlord.move_build put-back \
  --client <client> --app <the landlord's name for the app>
```

It works from any state, for as long as the old application is there, also
[when the new one was deleted](#when-an-application-was-deleted). Once the old one is deleted it refuses, and nothing is
changed. It says what it will do, in the line
`what the way back from the landlord's build will do`. It gives the old one each variable that was set since, starts it at
the commit that runs now, and hands over the domains that the app has now, one that was added since too, in the same way,
with no gap. Then it stops the new one and keeps it.
Coolify builds the app again, and the next deploy reaches the old one. A variable that was taken off the new one since is
still on the old one, and a setting that was changed in Coolify since, such as a limit or the health check's path, is as it
was before the move: set it on the old one too, before the way back.

**When the new one runs but doesn't answer,** the way back stops, since an address may not answer while both serve. Then
run it with `--not-answering`. It goes on without that one check, and still waits until the old one is healthy, and until
each address answers once the new one is stopped.

The landlord's images of an app that went back stay on the server until it's moved again: the landlord removes old images
only of the apps that it builds now.

An app that went back can be moved again. The same new application is used, or another is made if that one was deleted.

An app that was taken over can't be put back to the shared network with `move_app put-back` while the landlord builds it:
it refuses, and this way back comes first.

## When an application was deleted

Each run looks first at which of the two applications Coolify still has. One counts as deleted only when Coolify itself
says that it doesn't have it. When Coolify doesn't answer, or answers anything else, the run is `couldn't check`, and
nothing is changed.

| Deleted | `state` | What to run | What it does |
|---|---|---|---|
| The new one | `moving`, `moved`, `going_back` | `put-back` | The old one serves the app again, and `state` is `back`. `move` refuses |
| The new one | `back` | Nothing | The old one serves. A later `move` makes another new one |
| The old one | `moving`, `going_back`, `back` | `move` | The new one serves the app, and `state` is `moved`. `put-back` refuses |
| The old one | `moved` | Nothing | The new one serves, and there's no way back |
| Both | Any | Neither works | See below |

If the one that was deleted served the app, the app is down until the command ends. Until then its asks are `couldn't check`
or fail. After it they go through again.

**Then look at the app by hand.** What was last set on the deleted application can't be read. So the command goes by what the
move's record holds, the commit and the domains, and by what the one that's left was given before. `examined`, in the last
line, says so. Compare these with what the app should have, and no command does it for you:

- **The commit.** If nothing of the deleted one still ran, it's the one of when the move, or the way back, was last begun. A
  deploy since isn't in it: have the instance deploy that commit again.
- **The variables and the settings**, in Coolify, on the application that's left. Set what's missing. A new application that was
  deleted from under its move, or one whose old one went before the variables were copied, may have none of them, though the
  app is healthy.
- **The domains.** Add one that was added since.

**When both were deleted,** each command refuses, and changes nothing: there's nothing left to start. The app is down, and its
asks fail. Its database isn't touched. Don't edit or delete a record, and don't ask for a create of the app's name: the
landlord still holds that name, so it would answer that the app is there, and make nothing. Tell the Warden, who then either:

- has Coolify's own database restored from a backup of before the deletion, which brings the applications back with their uuids.
  Then run `show`, and the command for the `state` that it gives; or
- has the instance create the app anew, under another name, at the same domains and with the app's database. The old name's
  limits stay in the client's share, twice while `state` is `moving` or `going_back`, so look at the share first.

## Removing the old application

The old one is stopped, and has no domain. It doesn't count in the client's share, nor in `apps_coolify_builds`. Keep it
for as long as you may want the way back: **once it's deleted, there is none.** Nothing in SDS deletes it. When the app
has run well for long enough, by hand:

1. Run `show`. Its `state` has to be `moved`. Note `old`.
2. In Coolify, open the application with that uuid: it's in its page's address. Check that it's stopped and has no domain.
3. Delete it there. Leave the options that also delete volumes and networks off: it has none of its own.
4. Check that the app answers, and run `show` again: it says the same as before.

Never delete either application while `state` is `moving` or `going_back`. If one was deleted all the same, go by
[the table above](#when-an-application-was-deleted). Leave the record in `<state>/build-moves/` as it
is: it keeps both uuids the client's own, so that no list can give one to another client.

## How the domains move with no gap

From Coolify 4.7.13's source:

- The proxy goes by a container's labels, which Coolify writes as it makes the container
  (`app/Jobs/ApplicationDeploymentJob.php`). A change of an application's domains through the API changes what the next
  container gets, and leaves the running one alone (`update_by_uuid` in
  `app/Http/Controllers/Api/ApplicationsController.php`).
- Each router's name has its application's uuid in it (`bootstrap/helpers/docker.php`), so two containers can serve one
  address at the same time.
- A domain that another application has is refused with `409`, which names that application, unless the ask says
  `force_domain_override`. The command says it only when every domain refused is the other of its own two.
- Taking a domain from an application can have Coolify delete a DNS record that it manages, when no other application has
  the domain (`ManagedDnsRecordCleanup`). So the old one's are taken only after the new one has them.
- A stop removes the containers some time after the answer (`app/Actions/Application/StopApplication.php`). The record says
  that one was asked for, so a later run lets it end before it starts that application again.

## What a first run has to check

None of this has run against a real Coolify. With a test client's app that has a database, a variable of each kind, and a
second domain:

- The create's reply: no domain, no automatic deploy, the health check on, and the client's own network.
- Every variable and its flags on both, side by side in Coolify, an empty one and one with a `$` in it among them.
- That Coolify's token gets every setting the command reads. Coolify gives some only to a token with `read:sensitive`.
- Ask each address every second, from outside the server, from before the move until after it. No answer may be missing, and
  none may be a proxy's error. Do the same for the way back.
- That the `409` names the old application in `conflicts`, and that the forced ask leaves the old one's domains.
- The labels of both containers while both serve (`docker inspect`), and the certificate for each address.
- How long a stop takes, and that it leaves the images and the client's network.
- The app's running-commit address gives the same commit before, during, and after.
- Then a deploy, a migration, a variable, and a restart from the instance, and a rerun of `sds-onboard`.
- The app's pages, for a value that Coolify's build was given and the landlord's wasn't.
- Ctrl-C while it waits, and the same command again.
- What Coolify answers for an application that was deleted: `404`, with the message `Application not found.` Delete the new one
  of a test app that has moved, and run `put-back`. Look at how long its container outlives it.
- The next night's copy of the landlord's state has the record (`state/build-moves/`).
