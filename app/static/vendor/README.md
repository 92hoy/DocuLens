# 로컬 번들 자산

인터넷 연결 없이 화면이 동작하도록 외부 CDN 대신 저장소에 포함한 파일입니다.

| 파일 | 출처 | 버전 | 라이선스 |
| :--- | :--- | :--- | :--- |
| `tailwind.css` | tailwindcss (빌드 결과물) | 3.4.19 | MIT |
| `chart.umd.js` | chart.js | 4.4.7 | MIT |
| `swagger-ui-bundle.js`, `swagger-ui.css` | swagger-ui-dist | 5.36.0 | Apache-2.0 |
| `fonts/PretendardVariable.woff2` | pretendard | 1.3.9 | OFL-1.1 |
| `fonts/jetbrains-mono-*.woff2` | @fontsource/jetbrains-mono | 6.0.1 | OFL-1.1 |

`index.html`이나 `app/static/*.js`에서 Tailwind 클래스를 새로 쓰면 저장소 루트에서 다시 빌드하세요.

```bash
npx tailwindcss@3.4.19 -c frontend/tailwind.config.js -i frontend/tailwind.css -o app/static/vendor/tailwind.css --minify
```
