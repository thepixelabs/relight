# Goes in thepixelabs/homebrew-tap as Formula/backtabs.rb once v0.1.0 is tagged.
# Fill sha256 from:
#   curl -sL https://github.com/thepixelabs/backtabs/archive/refs/tags/v0.1.0.tar.gz | shasum -a 256
class Backtabs < Formula
  desc "Reopen your Claude Code and agy sessions after a crash or reboot"
  homepage "https://backtabs.pixelabs.net"
  url "https://github.com/thepixelabs/backtabs/archive/refs/tags/v0.1.0.tar.gz"
  sha256 "REPLACE_WITH_SHA256"
  license "MIT"

  depends_on "python@3.13"

  def install
    libexec.install "backtabs"
    (bin/"backtabs").write <<~SH
      #!/bin/sh
      PYTHONPATH="#{libexec}" exec "#{Formula["python@3.13"].opt_bin}/python3.13" -m backtabs "$@"
    SH
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/backtabs --version")
  end
end
