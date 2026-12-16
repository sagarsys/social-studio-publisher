# Social Studio cloud publisher
One publisher for every brand the social-studio plugin posts to Instagram and Facebook by script (today Soul Blueprint and Memento Magic; each spec names its `account`). Repo: sagarsys/social-studio-publisher (renamed from soulblueprint-publisher; GitHub redirects the old name).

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
- Local clone made before the rename: run `git remote set-url origin https://github.com/sagarsys/social-studio-publisher.git` once in it.
- GitHub can start scheduled runs 5 to 20 minutes late. Posts go out around their time, not to the minute.
- To add a post: put its spec in `specs/` with `approved: true` and push.
- `cloud.json` `post_from`: specs before this time are ignored (they were handled on the Mac).

## Second account: Memento Magic
Specs with `"account": "memento-magic"` post to the Memento Magic Instagram account and Facebook Page instead. Their ids start with `mm-`, and their pictures and reels are served from memento-magic.app.
To switch it on, add these repo secrets (Settings > Secrets and variables > Actions, or `gh secret set NAME`, which asks for the value without showing it):
- `MM_IG_USER_ID`: the Memento Magic Instagram business account id. Required.
- `MM_FB_PAGE_ID`: the Memento Magic Facebook Page id, for the Facebook cross-post.
- `MM_META_ACCESS_TOKEN`: only if the Soul Blueprint token can't reach the new account. If you assign the new Page and Instagram account to the same system user, leave it out and the Soul Blueprint token is used.
- `MM_FB_PAGE_ACCESS_TOKEN`: optional, same as for Soul Blueprint.
Until `MM_IG_USER_ID` is set, Memento Magic specs show NOT READY in a check run and never post. The Soul Blueprint posts are not affected.
