# MCM 診斷日誌修正版

基準：`pookjw/HermesEnabler` 的 `f428f91d7270f53f738429a17fb6a5d51f924284`。
此目錄包含完整原始碼、診斷修改、測試及公開 SE2 日誌核對紀錄。沒有建立 IPA、簽署或安裝。

## 本輪修改

僅修改 `HermesEnabler2/BQCore.m` 的 `bq_query_escape` 診斷。原查詢路徑、flags、token 釋放、成功路徑與 legacy handle 回傳值保留。
原本的 `-5` 仍作為呼叫端相容值使用，但不再印成沒有執行過的 consume 回傳值。

| 情況 | token_state | consume_called | consume_result | outcome |
|---|---|---|---|---|
| 沒有 token | missing | NO | not_run | no_token |
| 有 token，但 consume 函式不可用 | present | NO | not_run | consume_unavailable |
| consume 已執行並回傳負數 | present 或 empty | YES | 實際負數 | consume_failed |
| consume 已執行並回傳非負數 | present 或 empty | YES | 實際 handle，0 也有效 | consumed |

日誌補上固定 16 位十六進位 `flags`、`flags_applied`、`identifier_api`、`domain`、`token_state`、`consume_called`、`consume_result`、`consume_errno` 及 `outcome`。
`flags_applied=YES` 只表示本機呼叫了 flags setter，不代表 daemon 接受參數或已授權。
errno 在 consume 前清零，失敗時立即擷取；若回傳負數但 errno=0，拒絕原因未知，不能自行解讀為 EPERM。
成功後仍記錄 `write_access=unverified`。不輸出 token 內容。

## 離線驗證

在 macOS、Python 3 及 Apple Command Line Tools 環境執行：

```sh
python3 tests/run_offline_checks.py
```

測試擷取實際修改過的 `bq_query_escape` 函式，使用本機 Foundation 編譯；MCM 查詢與 token consumer 全部由測試替身提供。
替身只產生記憶體中的固定資料，不載入私有 MCM library、不查詢真實容器、不建立 symlink、不嘗試系統寫入、不連接裝置。
測試觀察真正的函式輸出、consume 呼叫次數、flags setter 與 legacy 回傳行為。

涵蓋：無 token、consumer 不可用、consume 失敗、有效 handle=0、空 token、flags setter 缺少、失敗未設定 errno，以及真正回傳 -5 的 consumer。
另執行原專案的 layout 與 C recovery 純資料測試。
這些測試不證明 watchOS App 完整建置成功、私有 API ABI 正確、實機授權或常亮成功；本機未進行 Xcode watchOS 建置。

## App Group 核對

來源 entitlement 模板為 `group.$(COMPANION_BUNDLE_IDENTIFIER)`，預設展開為 `group.com.example.HermesEnabler`。
原始公開 SE2 日誌第 2 行有非空 App Group ID 與容器根目錄，第 3 行為 `core init ok=1`，不符合單純完全缺少 App Group 的症狀。
公開 log 的識別值已去識別化；它的 `group.example.appgroup` 與來源模板不同，不能因此判定真實設定錯誤。
App Group 本來也不必與 bundle ID 字串完全相同，只要成品簽章、profile 與所用群組授權相符。
本次沒有該回報者的已簽署 App 或 embedded provisioning profile，不能證明群組授權完全正確，亦沒有足夠依據代換實際群組 ID。
因此不改 bundle ID、App Group 或簽署設定，避免憑去識別化名稱製造錯誤修正。

## 整份 SE2 log 與三條路徑

公開附件共 2,499 行、156 輪，每輪有 10 策略，共 1,560 筆；全部 `token=NO consume=-5`。
對照同時期參考來源，token 為 NULL 時不會呼叫 consume，-5 為程式 sentinel，不是 errno 5。
156 輪重複紀錄不等於 156 種不同 flags 組合。
第 7、9、13、15 行等的 `posix=2` 是 ENOENT，沒有證明 EPERM。

| PoC | 這份 SE2 log 的證據 | 尚未證明 |
|---|---|---|
| Geod-MCM | 第 18 行及後續 class12 回傳空 result、沒有 token | 正式 PoC 六層 traversal 的逐字參數與真實 flags；activation、可寫開檔皆未到達 |
| worse_query | 第 4、5 行及後續 class7 有 result 但沒有 token | 原始 flags 未記錄；沒有 consume 或寫入成功證據 |
| InstallCoordination | 第 17 行只有 MobileGestalt 的 class13-direct | 未查詢 InstallCoordination 群組及其三個狀態目錄，不能算這個 PoC 已在 SE2 測過 |

原始 log 不含硬體識別碼、`23U95`、建置 commit、flags 或已簽署 entitlement；SE2 與 watchOS 26.6.1 的身分來自發布者敘述。
log 標題的 `iOS 26.6.1` 是參考程式共用的文字，不能因此認定測試其實在 iPhone 上。

參考來源的 class7 首選 `0x0800000000` 與 worse_query alternate `0x0000000800000000` 數值相同；fallback `0x8100000000` 與 worse_query regular `0x8000000000` 不同。
這是原始碼比對，不能回填成舊 log 已觀察到的實際 flags，也不是已知可用的 SE2 修法。
Geod 兩個 traversal 字串在標準 POSIX 路徑正規化後指向相同目錄；MCM 對 lexical path 的實際處理仍未驗證。

結論：這份 SE2 log 證明查詢/token 階段失敗，沒有足夠證據分清簽署設定、旗標語意或特定 sandbox 規則的根因；不能拿 Series 7／8 的 EPERM 實測代替 SE2。
沒有發現適用 SE2／26.6.1 的已證實寫入方法。

詳細核對與來源 pin 見 `docs/log-and-appgroup-audit.json`；公開原始附件見 `docs/evidence/SE2-public-sanitized-bqtool.log`。
