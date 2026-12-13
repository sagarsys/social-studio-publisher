# Soul Blueprint cloud publisher
Posts the approved specs in `specs/` to Instagram (and the Facebook Page, if set) from GitHub Actions, so your Mac can be off.
Every 15 minutes it posts any approved spec whose `scheduled_for` time has passed, once. `published.json` records each post before it is sent, so a re-run never posts twice. A post more than 6 hours late is marked `missed`, not posted, and the run fails so GitHub emails you.

## Setup (about 15 minutes, on your Mac, in Terminal)
1. `cd ~/Claude/Projects/"Soul Blueprint"/cloud-publisher`
2. `gh auth login` (if not signed in yet)
3. `git init && git add -A && git commit -m "cloud publisher"`
4. `gh repo create soulblueprint-publisher --private --source . --push`
5. `./set_secrets.sh` (copies the Meta token and IDs into GitHub secrets; nothing is printed)
6. On GitHub: Actions > publish-due-posts > Run workflow > mode `check`. Every spec must say READY.
7. Tell Claude it passed. Claude then turns off the matching Claude scheduled tasks so nothing posts twice.

## Notes
- GitHub can start scheduled runs 5 to 20 minutes late. Posts go out around their time, not to the minute.
- To add a post: put its spec in `specs/` with `approved: true` and push.
- `cloud.json` `post_from`: specs before this time are ignored (they were handled on the Mac).
