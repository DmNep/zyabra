class Zyabra < Formula
  desc "Local RU/EN keyboard layout switcher that stores nothing and never uses the network"
  homepage "https://github.com/DmNep/zyabra"
  url "https://github.com/DmNep/zyabra/releases/download/v0.1.15/zyabra-0.1.15-macos-aarch64"
  version "0.1.15"
  sha256 "f6926ac78a990c869fcba631d7d625cf7d46275449feeac3f946d9ad4a6a6d0d"
  license "MIT"

  depends_on :macos
  depends_on arch: :arm64

  def install
    bin.install "zyabra-0.1.15-macos-aarch64" => "zyabra"
  end

  test do
    assert_match "Зябра", shell_output("#{bin}/zyabra help")
  end
end
