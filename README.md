# Titos Extras

Icon pack, font và tranh cho [Titos](https://github.com/titoetoet/titos) (Kindle). Trên Kindle:
**Settings → Home → Downloads** (hoặc ngay trong trang **Icons**, **Reading → Fonts**, trang chọn
tranh), bấm **Download**; khi gói có bản mới, cạnh nó hiện **Update**.

## Cách hoạt động

1. Mỗi gói là một thư mục `packs/<kind>/<id>/` gồm `pack.toml` và `files/`.
2. Push lên `main` → GitHub Action (`.github/workflows/publish.yml`) chạy `tools/build.py`:
   kiểm tra gói, đóng mỗi gói thành `<kind>-<id>-<version>.tar.gz`, viết `index.json` (tên,
   phiên bản, kích thước, sha256 của từng gói), ký `index.json` bằng minisign, rồi đẩy tất cả lên
   release **`catalog`** của repo này (thay bản cũ, xóa phiên bản không còn dùng).
3. Kindle đọc `https://github.com/titoetoet/titos-extras/releases/download/catalog/index.json`,
   kiểm tra chữ ký, tải gói, kiểm tra sha256, giải nén vào đúng chỗ Titos vẫn đọc. Gói chỉ có
   dữ liệu: không có gì trong gói được chạy.

**Ra bản mới của một gói** = sửa file trong `files/`, tăng `version` trong `pack.toml`, push.
Kindle thấy `version` khác bản đã cài ⇒ hiện **Update**. Không tăng `version` thì Kindle không
biết là có thay đổi.

Pull request chỉ chạy bước kiểm tra (`tools/build.py --check`), không phát hành.

## `pack.toml`

```toml
name = "Wibu"                      # tên hiện trên Kindle
version = "1.0.0"                  # đổi mỗi lần ra bản mới
description = "Một dòng ngắn"      # tùy chọn
author = "Ai làm"                  # tùy chọn
license = "SIL Open Font License 1.1"   # bắt buộc: cái gì cho phép chia sẻ nó
min_build = 0                      # tùy chọn: build Titos thấp nhất dùng được gói
```

`id` là tên thư mục (chữ, số, `-`, `_`), không đổi giữa các phiên bản.

## Các loại gói

| `kind` | Trong `files/` | Cài vào (trên Kindle) | Chọn ở |
|---|---|---|---|
| `icons` | `ui-*.svg` (tên như `assets/icons` của Titos), `art-*.png` cho layout Wibu | `/mnt/us/icons/<id>/` | Home → Icons |
| `fonts` | `*.ttf`, `*.otf` (một tầng thư mục con được phép) | `/mnt/us/fonts/<id>/` | Display của trình đọc, Typeface |
| `pictures` | `home/*.png…` (ảnh nền Home), `sleep/*.png…` (màn hình ngủ) | `/mnt/us/wallpapers/home/`, `…/sleep/` | Home → Home picture; Resting → Sleep screen |

File giấy phép (`*.txt`, `*.md`, `LICENSE`, `OFL`) được phép ở mọi gói. File khác loại thì build
báo lỗi (Titos cũng sẽ bỏ qua nó).

Quy định cho icon: xem `docs/icon-packs/wibu-brief.md` trong repo Titos (SVG 24×24, chỉ hình
khối đen trắng, không chữ, không ảnh nhúng, không style). `tools/build.py` từ chối SVG có
`<text>`, `<image>`, `<style>`, `<script>` hoặc link ra ngoài.

Tranh: 1264 × 1680 px cho màn hình Oasis 3, xám (e-ink).

## Bản quyền

Repo này public: **chỉ đưa lên những gì được phép phân phối lại**. Font OFL/Apache, ảnh và
icon tự vẽ hoặc CC. Không dùng nhân vật, logo hay tranh có bản quyền của người khác.

## Thử trên máy

```sh
python3 tools/build.py /tmp/catalog            # build vào /tmp/catalog
cd /tmp/catalog && python3 -m http.server 8765
```

Trong `titos.toml` của Kindle (hoặc `settings-data/titos.toml` của giả lập Settings):

```toml
[extras]
catalog = "http://<máy-tính>:8765/"
```

(Để trống `catalog = ""` là tắt tải gói.)

## Ký catalog (một lần)

```sh
tools/setup-signing.sh
```

Script tạo khóa minisign (lưu ở `~/.config/titos/`), đưa nửa bí mật vào secret
`MINISIGN_SECRET_KEY` của repo, và in nửa công khai. Dán nửa công khai vào
`deploy/titos-extras.pub` của Titos rồi build lại Titos: từ đó Kindle từ chối catalog không có
chữ ký đúng. Khi chưa có khóa, Action vẫn phát hành (không ký) và Kindle vẫn kiểm tra sha256
của từng gói, lấy từ index tải qua HTTPS.
