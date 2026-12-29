# Homebrew Tap Setup for Termvane

Publish Termvane to Homebrew in 3 quick steps:

1. Create a public GitHub repository named **`homebrew-tap`** under `faridl29`:
   `https://github.com/faridl29/homebrew-tap`
2. Place `termvane.rb` inside `Formula/termvane.rb` in that repository.
   - Whenever you push a `v*` release tag to `faridl29/Termvane`, GitHub Actions automatically computes the tag tarball's real SHA256 and attaches a ready-to-use `termvane.rb` file to the GitHub Release assets.
3. Users can then install and upgrade via:

```bash
brew install faridl29/tap/termvane
brew upgrade termvane
```

## Optional: Auto-update the tap on every release

Create a fine-grained Personal Access Token (or classic `repo` token) with **Contents: Read and write** access to `faridl29/homebrew-tap`, then save it as a repository secret named **`HOMEBREW_TAP_TOKEN`** in `faridl29/Termvane` → *Settings → Secrets and variables → Actions*.

Once configured, `.github/workflows/release.yml` updates `Formula/termvane.rb` automatically on every `v*` tag push.
