class Termvane < Formula
  include Language::Python::Virtualenv

  desc "Local-first App Store Optimization (ASO) workbench"
  homepage "https://github.com/faridl29/Termvane"
  url "https://github.com/faridl29/Termvane/archive/refs/tags/v1.0.0.tar.gz"
  sha256 "REPLACE_WITH_TAG_TARBALL_SHA256"
  license "MIT"
  head "https://github.com/faridl29/Termvane.git", branch: "main"

  depends_on "python@3.12"

  def install
    virtualenv_install_with_resources
  end

  def caveats
    <<~EOS
      Run Termvane with:
        termvane

      Your local SQLite database is stored in:
        ~/Library/Application Support/Termvane/termvane.db (macOS)
        ~/.local/share/termvane/termvane.db (Linux)
    EOS
  end

  test do
    assert_match "Termvane", shell_output("#{bin}/termvane --version")
  end
end
