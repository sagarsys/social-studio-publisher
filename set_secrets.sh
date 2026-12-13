#!/bin/bash
# Run this yourself on your Mac, inside this folder, after `gh auth login` and creating the repo.
# It copies the Meta credentials from ../meta-social.config.json into GitHub repo secrets.
# Values are piped straight to gh and never printed.
set -euo pipefail
CFG="../meta-social.config.json"
get() { python3 -c "import json,sys;a=json.load(open('$CFG'))['accounts']['default'];v=a.get('$1');sys.stdout.write(v) if v else sys.exit(3)"; }
get access_token | gh secret set META_ACCESS_TOKEN
get ig_user_id   | gh secret set IG_USER_ID
get fb_page_id 2>/dev/null | gh secret set FB_PAGE_ID || echo "no fb_page_id (Facebook cross-post stays off)"
get fb_page_access_token 2>/dev/null | gh secret set FB_PAGE_ACCESS_TOKEN || echo "no page token (fetched at run time)"
echo "Secrets set. Now run the workflow by hand with mode=check."
