using System;
using System.Collections.Generic;
using TMPro;
using UnityEngine;

namespace PiesP.Korean
{
    // Build 27617545 stores these labels outside the localization tables.
    // Keep the original strings intact, especially the saved history queue.
    internal sealed class PanelText : ITextPreprocessor
    {
        private readonly List<TMP_Text> bound = new List<TMP_Text>();

        private const float ClientWidth = 92f;
        private DialogBubbleWidth client;
        private float originalWidth;

        // The trade panel starts 210 logical pixels from the speaker. At 2x, leave 26 for padding.
        private void FitClientBubble(bool korean)
        {
            if (client && client.maxWidth == ClientWidth) client.maxWidth = originalWidth;
            client = null;
            var dialog = DialogUIManager.Instance;
            if (!korean || !dialog || !dialog.clientBubble || !dialog.clientBubble.textfield) return;
            var bubble = dialog.clientBubble;
            var sizing = bubble.textfield.GetComponentInParent<DialogBubbleWidth>(true);
            if (!sizing || sizing.tmp != bubble.textfield || sizing.maxWidth <= ClientWidth) return;
            client = sizing;
            originalWidth = client.maxWidth;
            client.maxWidth = ClientWidth;
        }

        private DialogUIManager dialogUI;
        private Transform firstChoice;
        private Vector3 originalChoice;
        private float originalClientX;
        private float lastScale;

        // The game positions the name and subsequent choices relative to their leaders.
        // Move only the leaders and let the stock scaler preserve spacing and hit targets.
        private void LayoutBubbles()
        {
            if (!dialogUI || !dialogUI.clientBubble) return;
            float scale = EmporiumOption.DialogBubbleScale;
            if (scale == lastScale) return;
            lastScale = scale;
            var speaker = dialogUI.clientBubble.transform;
            var position = speaker.localPosition;
            // Keep the right edge clear of the trade tablet without narrowing Korean text.
            position.x = originalClientX - 208f * Mathf.Max(0f, scale - 1f);
            speaker.localPosition = position;
            if (firstChoice)
            {
                // At larger sizes the third choice would cover the counter terminal.
                firstChoice.localPosition = originalChoice + new Vector3(-1070f, scale > 1f ? 312f : 180f, 0f);
            }
            dialogUI.ApplyBubbleScale();
        }

        private void BindBubbles(bool korean)
        {
            Canvas.willRenderCanvases -= LayoutBubbles;
            if (dialogUI && dialogUI.clientBubble)
            {
                var speaker = dialogUI.clientBubble.transform;
                var position = speaker.localPosition;
                position.x = originalClientX;
                speaker.localPosition = position;
                if (firstChoice) firstChoice.localPosition = originalChoice;
                dialogUI.ApplyBubbleScale();
            }
            firstChoice = null;
            dialogUI = korean ? DialogUIManager.Instance : null;
            if (!dialogUI || !dialogUI.clientBubble) return;
            originalClientX = dialogUI.clientBubble.transform.localPosition.x;
            var choices = dialogUI.dialogChoiceBubbles;
            if (choices != null && choices.Count > 0 && choices[0])
            {
                var t = choices[0].transform;
                var canvas = t.parent as RectTransform;
                if (canvas && canvas.rect.width >= 1919.9f && Mathf.Abs(t.localPosition.x - 162.86f) < 0.1f)
                {
                    firstChoice = t;
                    originalChoice = t.localPosition;
                }
            }
            lastScale = 0f;
            LayoutBubbles();
            Canvas.willRenderCanvases += LayoutBubbles;
        }

        private TextMeshProUGUI repHeader;
        private RectTransform info;
        private float originalIconX;

        // GetWindow hides the entire bargain panel before the game measures this title.
        // Recheck against the live line when TMP actually renders it.
        private void FitReputationIcon(TMP_TextInfo text)
        {
            if (!info || !repHeader || !repHeader.isActiveAndEnabled || text.lineCount != 1 || text.characterCount == 0) return;
            var position = info.anchoredPosition;
            position.x = (repHeader.rectTransform.rect.width + Mathf.Ceil(repHeader.preferredWidth)) / 2f + 8f;
            if (!Mathf.Approximately(info.anchoredPosition.x, position.x)) info.anchoredPosition = position;
        }

        private void BindFooter(bool korean)
        {
            if (repHeader) repHeader.OnPreRenderText -= FitReputationIcon;
            if (info) info.anchoredPosition = new Vector2(originalIconX, info.anchoredPosition.y);
            info = null;
            repHeader = null;
            if (!korean || !BargainUIManager.Instance) return;
            var frame = UnityEngine.Object.FindObjectOfType<BargainPanelFrame>(true);
            if (!frame || !frame.footer || !frame.repHeader) return;
            info = frame.footer.Find("Info") as RectTransform;
            if (!info) return;
            originalIconX = info.anchoredPosition.x;
            repHeader = frame.repHeader;
            repHeader.OnPreRenderText += FitReputationIcon;
            repHeader.havePropertiesChanged = true;
            repHeader.SetVerticesDirty();
        }

        private SpriteDict portraits;
        private Sprite clerk;
        private string portraitKey;

        // CreateLotteryRep uses the localized trade official's name as a sprite key.
        // Use the same clerk as the permit official, without replacing a supplied sprite.
        private void BindClerk(bool korean)
        {
            if (portraits && portraits.spriteDictionary != null &&
                portraits.spriteDictionary.TryGetValue(portraitKey, out var current) && current == clerk)
                portraits.spriteDictionary.Remove(portraitKey);
            portraits = null;
            clerk = null;
            var sprites = SpriteDict.Instance;
            if (!korean || !sprites || sprites.spriteDictionary == null ||
                !Catalog.Rows.TryGetValue(("ClientName", "name_trade_board_official"), out portraitKey) ||
                sprites.spriteDictionary.ContainsKey(portraitKey) ||
                !sprites.spriteDictionary.TryGetValue(SpriteDict.GetClerkSpriteName(), out clerk) || !clerk) return;
            sprites.spriteDictionary.Add(portraitKey, clerk);
            portraits = sprites;
        }

        public void Refresh(bool korean)
        {
            foreach (var label in bound)
            {
                if (!label || label.textPreprocessor != this) continue;
                label.textPreprocessor = null;
                label.havePropertiesChanged = true;
                label.SetAllDirty();
            }
            bound.Clear();
            FitClientBubble(korean);
            BindBubbles(korean);
            BindFooter(korean);
            BindClerk(korean);
            if (!korean) return;

            if (MainMenuUIController.Instance) Bind(MainMenuUIController.Instance.versionTMP);
            if (ModUIManager.Instance) BindPanel(ModUIManager.Instance.panel, "TitleTMP");
            if (RecorderUIManager.Instance) BindPanel(RecorderUIManager.Instance.ScrollViewContent);
            var paper = PaperUIManager.Instance;
            if (!paper) return;
            BindPanel(paper.cardMining);
            BindPanel(paper.cardPharma);
            BindPanel(paper.cardChem);
            BindPanel(paper.cardRev);
            BindPanel(paper.JoeWildBusinessCard);
        }

        private void BindPanel(GameObject panel, string name = null)
        {
            if (!panel) return;
            foreach (var label in panel.GetComponentsInChildren<TextMeshProUGUI>(true))
                if (name == null || label.name == name) Bind(label);
        }

        private static readonly string VersionPrefix = string.Format(Catalog.Rows[("MainMenu", "load_version")], "");
        private static readonly string DuplicateVersion = VersionPrefix + "VERSION ";
        private static readonly string Rent = Catalog.Rows[("MainMenu", "difficulty_effect_rent_increase")];
        private static readonly string RoundedRent = string.Format(Rent, 2);

        public static bool IsMenuCorrection(TMP_Text label)
        {
            var value = label.text;
            if (string.IsNullOrEmpty(value)) return false;
            if (value.StartsWith(DuplicateVersion, StringComparison.Ordinal))
                return label.name == "Version";
            if (value != RoundedRent || label.name != "row") return false;
            // The cozy card rounds its 1.025 multiplier to a whole percent.
            var plate = label.transform.parent?.parent?.parent;
            return plate && plate.name == "plate_cozy";
        }

        public void Bind(TMP_Text label)
        {
            if (!label || label.textPreprocessor != null) return;
            bound.RemoveAll(item => !item);
            bound.Add(label);
            label.textPreprocessor = this;
            label.havePropertiesChanged = true;
            label.SetAllDirty();
        }

        public string PreprocessText(string text)
        {
            if (string.IsNullOrEmpty(text)) return text;
            if (text == RoundedRent) return string.Format(Rent, "2.5");
            if (text.StartsWith(DuplicateVersion, StringComparison.Ordinal))
                return VersionPrefix + text.Substring(DuplicateVersion.Length);
            const string player = "@label0";
            const string customer = "@label1";
            if (text.StartsWith(player, StringComparison.Ordinal))
                return "@label2" + text.Substring(player.Length);
            if (text.StartsWith(customer, StringComparison.Ordinal))
                return "@label3" + text.Substring(customer.Length);
            if (text.StartsWith("@label4", StringComparison.Ordinal))
                return "@label5" + text.Substring("@label4".Length);
            return text switch
            {
                "@label6" => "@label7",
                "@label8" => "@label9",
                "@label10" => "@label11",
                "@label12" => "@label13",
                "@label14" => "@label15",
                "@label16" => "@label17",
                "@label18" => "@label19",
                _ => text
            };
        }
    }
}
