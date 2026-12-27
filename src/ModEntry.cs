using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;
using UnityEngine.ResourceManagement.AsyncOperations;
using UnityEngine.Localization;
using UnityEngine.Localization.Metadata;
using UnityEngine.Localization.Tables;
using UnityEngine.Localization.Settings;
using UnityEngine.Localization.Components;
using Log = UnityEngine.Debug;

namespace PiesP.Korean
{
    public sealed class ModEntry : IMod
    {
        private string id;
        private bool enabled;
        private readonly PanelText panels = new PanelText();
        private TMPro.TMP_FontAsset fallback;
        private readonly HashSet<string> initialized = new HashSet<string>();
        private int generation;
        private bool duplicate;
        private string problem;
        private GameObject notice;
        private static readonly FieldInfo Languages = typeof(MainMenuUIController).GetField(
            "LOCALE_DROPDOWN", BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public);

        // Text can be measured before the locale callback switches the primary font.
        private void InstallFont()
        {
            if (FontLoader.Instance == null) return;
            var font = FontLoader.Instance.koreanFont;
            var fonts = TMPro.TMP_Settings.fallbackFontAssets;
            if (font == null || fonts == null || fonts.Contains(font)) return;
            fonts.Add(font);
            fallback = font;
        }

        // In build 27617545 GetWindow hides the new bargain panel. CreateWindow
        // reads this entry immediately before measuring it and hides the root
        // again before returning. Observe this lookup only during scene startup.
        private sealed class FooterMeasurement : IEntryOverride, IMetadata
        {
            public EntryOverrideType GetOverride(out TableReference table, out TableEntryReference entry)
            {
                table = default;
                entry = default;
                var manager = BargainUIManager.Instance;
                var root = manager ? manager.uiObject : null;
                if (root && !root.activeSelf && root.name == "BargainPanel")
                {
                    var frame = root.GetComponent<BargainPanelFrame>();
                    if (frame && frame.repHeader && frame.footer && !frame.footer.Find("Info"))
                        root.SetActive(true);
                }
                return EntryOverrideType.None;
            }
        }

        private readonly FooterMeasurement measurement = new FooterMeasurement();
        private StringTableEntry footerEntry;

        private void EndMeasurement()
        {
            footerEntry?.RemoveMetadata(measurement);
            footerEntry = null;
        }

        private void SceneLoaded(UnityEngine.SceneManagement.Scene scene, UnityEngine.SceneManagement.LoadSceneMode mode)
        {
            EndMeasurement();
            if (BargainUIManager.Instance && LocalizationSettings.SelectedLocale?.Identifier.Code == "ko")
            {
                var ui = LocalizationSettings.StringDatabase.GetTable("UI");
                if (ui && ui.LocaleIdentifier.Code == "ko")
                {
                    footerEntry = ui.GetEntry("bargain_ui_rep_mult");
                    footerEntry?.AddMetadata(measurement);
                }
            }
            if (ModHelper.StartCoroutine(id, BindPanels()) == null) EndMeasurement();
        }

        // Bind after Start has populated the recorder pool, including inactive rows.
        private IEnumerator BindPanels()
        {
            yield return null;
            EndMeasurement();
            if (!enabled) yield break;
            InstallFont();
            panels.Refresh(LocalizationSettings.SelectedLocale?.Identifier.Code == "ko");
            // MainMenuUIController.Start yields initialization before filling the picker.
            // A sceneLoaded callback can resume first, especially on return from the store.
            var menu = MainMenuUIController.Instance;
            if (!menu) yield break;
            yield return null;
            if (!enabled || !menu || menu != MainMenuUIController.Instance) yield break;
            RefreshLanguageLabel();
            ShowNotice();
        }

        public void Init(ModManifest manifest) => id = manifest.ID;

        public void OnEnable()
        {
            if (enabled || ModHelper.GetGameVersion() != "1.0.2.2")
            {
                Log.LogWarning("[PiesP-KO] Already active or unsupported build.");
                return;
            }

            if (!EnsureLanguage()) return;
            enabled = true;
            InstallFont();
            ModHook.OnModAssetsLoaded += AssetsLoaded;
        }

        private bool EnsureLanguage()
        {
            if (!(Languages?.GetValue(null) is ValueTuple<string, string>[] options))
            {
                Log.LogError("[PiesP-KO] Language menu unavailable.");
                return false;
            }

            var updated = Compatibility.EnsureKorean(options, out int duplicates);
            if (updated != options) Languages.SetValue(null, updated);
            if (duplicates != 0 && !duplicate)
            {
                duplicate = true;
                Log.LogWarning($"[PiesP-KO] {duplicates} duplicate Korean option(s). Keep only one base translation enabled.");
            }
            return true;
        }

        private void CheckOtherTranslations()
        {
            foreach (var mod in ModLoader.Mods)
            {
                if (mod.IsEnabled && Compatibility.IsBaseTranslation(mod.WorkshopId))
                {
                    duplicate = true;
                    Log.LogWarning($"[PiesP-KO] Another base translation is running (Workshop {mod.WorkshopId}). " +
                        "본편 한국어 번역 모드는 하나만 켠 뒤 게임을 다시 시작하세요.");
                }
            }
        }

        // Keep the notice independent of the localization system it diagnoses.
        private void ShowNotice()
        {
            var menu = MainMenuUIController.Instance;
            if (!menu || !menu.localeDropdown || !enabled) return;
            string message = problem ?? (duplicate ? "한국어가 중복 등록됐습니다. 본편 번역 모드는 하나만 켜 주세요." : null);
            if (message == null)
            {
                if (notice) UnityEngine.Object.Destroy(notice);
                notice = null;
                return;
            }
            var picker = menu.localeDropdown;
            if (!notice)
            {
                notice = new GameObject("PiesP Korean status", typeof(RectTransform), typeof(UnityEngine.UI.Image));
                var box = notice.GetComponent<RectTransform>();
                box.SetParent(picker.transform.parent, false);
                box.anchorMin = box.anchorMax = box.pivot = new Vector2(0.5f, 1);
                box.anchoredPosition = new Vector2(0, -12);
                box.sizeDelta = new Vector2(650, 64);
                var background = notice.GetComponent<UnityEngine.UI.Image>();
                background.color = new Color(0.13f, 0.11f, 0.18f, 0.97f);
                background.raycastTarget = false;
                var label = new GameObject("Message", typeof(RectTransform), typeof(TMPro.TextMeshProUGUI))
                    .GetComponent<TMPro.TextMeshProUGUI>();
                label.rectTransform.SetParent(box, false);
                label.rectTransform.anchorMin = Vector2.zero;
                label.rectTransform.anchorMax = Vector2.one;
                label.rectTransform.offsetMin = new Vector2(8, 2);
                label.rectTransform.offsetMax = new Vector2(-8, -2);
                label.alignment = TMPro.TextAlignmentOptions.Center;
                label.color = new Color(1, 0.88f, 0.56f);
                label.fontSize = 19;
                label.enableAutoSizing = true;
                label.fontSizeMin = 16;
                label.fontSizeMax = 19;
                label.raycastTarget = false;
            }
            var text = notice.GetComponentInChildren<TMPro.TextMeshProUGUI>(true);
            var font = FontLoader.Instance ? FontLoader.Instance.koreanFont : null;
            if (font) text.font = font;
            text.text = font ? "PiesP · " + message : "PiesP Korean: check active mods and restart.";
        }

        private void InitializationFailed()
        {
            problem = "언어 초기화 실패. 다른 모드를 끄고 다시 시작하세요.";
            foreach (var mod in ModLoader.Mods)
            {
                if (Compatibility.IsSarronaLookupFailure(mod.WorkshopId, mod.IsEnabled, mod.LoadError) &&
                    ModHelper.IsModRunning("local.ko.crimestatusbar"))
                {
                    problem = "사로나 로드 실패. Steam 속성 → 창작마당에서\n사로나를 수사 현황 바 위로 옮긴 뒤 다시 시작하세요.";
                    break;
                }
            }
            Log.LogError("[PiesP-KO] " + problem);
            ShowNotice();
        }

        // A second mod can change the array after OnEnable or leave a blank TMP label.
        // Updating the displayed option must not invoke ChangeLanguage or save preferences.
        private void RefreshLanguageLabel()
        {
            var menu = MainMenuUIController.Instance;
            if (!menu || !menu.localeDropdown || !EnsureLanguage()) return;
            var dropdown = menu.localeDropdown;
            var languages = (ValueTuple<string, string>[])Languages.GetValue(null);
            if (dropdown.options.Count != languages.Length)
            {
                Log.LogWarning("[PiesP-KO] Language menu and locale indices differ. Check enabled language mods.");
                return;
            }
            var font = FontLoader.Instance ? FontLoader.Instance.koreanFont : null;
            bool available = font && font.HasCharacters("한국어", out uint[] _, true, true);
            if (!available)
                Log.LogWarning("[PiesP-KO] Korean menu glyphs unavailable. Check fonts and restart.");
            for (int i = 0; i < languages.Length; i++)
            {
                if (languages[i].Item1 != "ko") continue;
                var option = dropdown.options[i];
                if (option == null) continue;
                if (string.IsNullOrWhiteSpace(option.text)) option.text = languages[i].Item2;
                if (!available && option.text == "한국어") option.text = "Korean";
                if (dropdown.value == i) dropdown.RefreshShownValue();
            }
        }

        // OnEnable runs before ModLoader registers this mod as running.
        private void AssetsLoaded(LoadedMod mod)
        {
            if (mod.Manifest.ID != id) return;
            ModHook.OnModAssetsLoaded -= AssetsLoaded;
            if (ModHelper.StartCoroutine(id, Prepare()) == null)
                Log.LogError("[PiesP-KO] Could not schedule localization.");
        }

        private IEnumerator Prepare()
        {
            // A failed early lookup in another mod can leave Unity's operation
            // unfinished indefinitely. Never force completion or reset shared handles.
            var deadline = Time.realtimeSinceStartup + Compatibility.TimeoutSeconds;
            var op = LocalizationSettings.InitializationOperation;
            while (enabled && op.IsValid() && !op.IsDone && Time.realtimeSinceStartup < deadline)
                yield return null;
            if (!enabled) yield break;
            if (!op.IsValid() || !op.IsDone || op.Status != AsyncOperationStatus.Succeeded)
            {
                // The failed Unity handle can precede the first menu frame.
                deadline = Time.realtimeSinceStartup + Compatibility.TimeoutSeconds;
                while (enabled && (!MainMenuUIController.Instance || !MainMenuUIController.Instance.localeDropdown)
                    && Time.realtimeSinceStartup < deadline)
                    yield return null;
                if (enabled) InitializationFailed();
                yield break;
            }
            LocalizationSettings.SelectedLocaleChanged += Selected;
            InstallFont();
            CheckOtherTranslations();
            yield return Populate(++generation);
            if (!enabled) yield break;
            TMPro.TMPro_EventManager.TEXT_CHANGED_EVENT.Add(MenuTextChanged);
            UnityEngine.SceneManagement.SceneManager.sceneLoaded += SceneLoaded;
            ModHelper.StartCoroutine(id, BindPanels());

            // On a Korean cold start, active labels may have cached missing entries
            // before the mod loaded. Rebind once to request fresh table entries.
            if (LocalizationSettings.SelectedLocale?.Identifier.Code != "ko") yield break;
            foreach (var label in UnityEngine.Object.FindObjectsOfType<LocalizeStringEvent>())
            {
                if (!label.isActiveAndEnabled) continue;
                label.enabled = false;
                label.enabled = true;
            }
        }

        // Load slots and difficulty cards are generated after the scene loads.
        private void MenuTextChanged(UnityEngine.Object changed)
        {
            if (MainMenuUIController.Instance && changed is TMPro.TextMeshProUGUI label && label && label.textPreprocessor == null &&
                LocalizationSettings.SelectedLocale?.Identifier.Code == "ko" && PanelText.IsMenuCorrection(label))
                ModHelper.StartCoroutine(id, BindMenuLabel(label));
        }

        private IEnumerator BindMenuLabel(TMPro.TextMeshProUGUI label)
        {
            // TMP cannot register a graphic for rebuild inside its own render callback.
            yield return null;
            if (enabled && label && LocalizationSettings.SelectedLocale?.Identifier.Code == "ko" &&
                PanelText.IsMenuCorrection(label)) panels.Bind(label);
        }

        private void Selected(Locale locale)
        {
            generation++;
            if (locale != null && locale.Identifier.Code == "ko" &&
                ModHelper.StartCoroutine(id, Populate(generation)) == null)
                Log.LogError("[PiesP-KO] Could not schedule language refresh.");
            panels.Refresh(locale?.Identifier.Code == "ko");
        }

        private IEnumerator Populate(int request)
        {
            var pending = new List<string>(Catalog.Tables);
            int translated = 0, preserved = 0, filled = 0, failures = 0;
            // Retry only unavailable tables after a short delay. Never replay
            // successful tables over another mod's work during the same request.
            float deadline = Time.realtimeSinceStartup + Compatibility.TimeoutSeconds;
            do
            {
                if (!enabled || request != generation) yield break;
                var locales = LocalizationSettings.AvailableLocales;
                var english = locales?.GetLocale("en");
                var korean = locales?.GetLocale("ko");
                var db = LocalizationSettings.StringDatabase;
                if (english == null || korean == null || db == null)
                {
                    yield return null;
                    continue;
                }
                for (int i = pending.Count - 1; i >= 0; i--)
                {
                    string table = pending[i];
                    try
                    {
                        var en = db.GetTableAsync(table, english);
                        var ko = db.GetTableAsync(table, korean);
                        if (!en.IsValid() || !ko.IsValid() || !en.IsDone || !ko.IsDone) continue;
                        if (en.Status != AsyncOperationStatus.Succeeded || ko.Status != AsyncOperationStatus.Succeeded)
                            throw new InvalidOperationException("Could not load localization tables");
                        var source = en.Result;
                        var target = ko.Result;
                        if (source == null || target == null) continue;
                        if (source.SharedData != target.SharedData || target.LocaleIdentifier.Code != "ko" ||
                            source.LocaleIdentifier.Code != "en")
                            throw new InvalidOperationException("Mismatched localization tables");

                        bool reapplied = initialized.Contains(table);
                        foreach (var row in source.Values)
                        {
                            var current = target.GetEntry(row.KeyId);
                            bool owned = Catalog.Rows.TryGetValue((table, row.Key), out var text);
                            if (Compatibility.Preserve(current?.LocalizedValue, row.LocalizedValue, text, reapplied))
                            {
                                if (owned) preserved++;
                                continue;
                            }
                            string value = owned ? text : row.LocalizedValue;
                            if (current == null) current = target.AddEntry(row.KeyId, value);
                            else if (current.LocalizedValue != value) current.Value = value;
                            if (current.IsSmart != row.IsSmart) current.IsSmart = row.IsSmart;
                            if (owned) translated++;
                            else filled++;
                        }
                        initialized.Add(table);
                    }
                    catch (Exception error)
                    {
                        failures++;
                        Log.LogError("[PiesP-KO] " + table + " " + error);
                    }
                    pending.RemoveAt(i);
                }
                if (pending.Count == 0) break;
                yield return new WaitForSecondsRealtime(0.1f);
            } while (Time.realtimeSinceStartup < deadline);
            if (!enabled || request != generation) yield break;
            int expected = Catalog.Rows.Count;
            bool complete = Compatibility.Complete(translated, preserved, expected, failures + pending.Count);
            problem = complete ? null : "일부 번역을 적용하지 못했습니다. 모드와 게임 버전을 확인하세요.";
            ShowNotice();
            if (complete)
                Log.Log($"[PiesP-KO] Applied {translated} translations, filled {filled} gaps. Preserved {preserved} overrides.");
            else
                Log.LogError($"[PiesP-KO] Partial localization: {translated} applied, {preserved} preserved, " +
                    $"{expected} expected. Failed tables: {failures}. Unavailable: {string.Join(", ", pending)}.");
            if (LocalizationSettings.SelectedLocale?.Identifier.Code == "ko")
                LocHelper.RunLocaleRefreshes();
        }

        // The game applies enable/disable changes on restart and discards these tables.
        public void OnDisable()
        {
            if (!enabled) return;
            enabled = false;
            generation++;
            initialized.Clear();
            duplicate = false;
            problem = null;
            if (notice) UnityEngine.Object.Destroy(notice);
            notice = null;
            EndMeasurement();
            UnityEngine.SceneManagement.SceneManager.sceneLoaded -= SceneLoaded;
            TMPro.TMPro_EventManager.TEXT_CHANGED_EVENT.Remove(MenuTextChanged);
            panels.Refresh(false);
            if (fallback != null) TMPro.TMP_Settings.fallbackFontAssets?.Remove(fallback);
            fallback = null;
            ModHook.OnModAssetsLoaded -= AssetsLoaded;
            LocalizationSettings.SelectedLocaleChanged -= Selected;
        }
    }
}
