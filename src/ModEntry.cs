using System;
using System.Collections;
using System.Reflection;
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
        }

        public void Init(ModManifest manifest) => id = manifest.ID;

        public void OnEnable()
        {
            if (enabled || ModHelper.GetGameVersion() != "1.0.2.2")
            {
                Log.LogWarning("[PiesP-KO] Already active or unsupported build.");
                return;
            }

            // This build uses a fixed array for both drawing and handling the menu.
            var field = typeof(MainMenuUIController).GetField("LOCALE_DROPDOWN",
                BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public);
            if (!(field?.GetValue(null) is ValueTuple<string, string>[] options))
            {
                Log.LogError("[PiesP-KO] Language menu unavailable.");
                return;
            }

            if (!Array.Exists(options, pair => pair.Item1 == "ko"))
            {
                Array.Resize(ref options, options.Length + 1);
                options[options.Length - 1] = ("ko", "한국어");
                field.SetValue(null, options);
            }

            enabled = true;
            InstallFont();
            ModHook.OnModAssetsLoaded += AssetsLoaded;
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
            yield return LocalizationSettings.InitializationOperation;
            if (!enabled) yield break;
            LocalizationSettings.SelectedLocaleChanged += Selected;
            InstallFont();
            Populate();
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
            if (locale != null && locale.Identifier.Code == "ko") Populate();
            panels.Refresh(locale?.Identifier.Code == "ko");
        }

        private static void Populate()
        {
            var locales = LocalizationSettings.AvailableLocales;
            var english = locales.GetLocale("en");
            var korean = locales.GetLocale("ko");
            if (english == null || korean == null)
            {
                Log.LogError("[PiesP-KO] Missing locale.");
                return;
            }

            int translated = 0, fallback = 0;
            var db = LocalizationSettings.StringDatabase;
            foreach (var table in Catalog.Tables)
            {
                try
                {
                    var source = db.GetTable(table, english);
                    var target = db.GetTable(table, korean);
                    if (source == null || target == null || source.SharedData != target.SharedData ||
                        target.LocaleIdentifier.Code != "ko" || source.LocaleIdentifier.Code != "en")
                        throw new InvalidOperationException("Mismatched localization tables");

                    foreach (var row in source.Values)
                    {
                        var current = target.GetEntry(row.KeyId);
                        bool reviewed = Catalog.Rows.TryGetValue((table, row.Key), out var text);
                        if (!reviewed && !string.IsNullOrEmpty(current?.LocalizedValue)) continue;
                        string value = reviewed ? text : row.LocalizedValue;
                        if (current == null) current = target.AddEntry(row.KeyId, value);
                        else if (current.LocalizedValue != value) current.Value = value;
                        if (current.IsSmart != row.IsSmart) current.IsSmart = row.IsSmart;
                        if (reviewed) translated++;
                        else fallback++;
                    }
                }
                catch (Exception error)
                {
                    Log.LogError("[PiesP-KO] " + table + " " + error);
                }
            }
            Log.Log("[PiesP-KO] Applied " + translated + " translations, filled " + fallback + " gaps.");
            if (LocalizationSettings.SelectedLocale?.Identifier.Code == "ko")
                LocHelper.RunLocaleRefreshes();
        }

        // The game applies enable/disable changes on restart and discards these tables.
        public void OnDisable()
        {
            if (!enabled) return;
            enabled = false;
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
