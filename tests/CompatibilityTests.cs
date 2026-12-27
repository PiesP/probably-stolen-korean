using System;
using System.Linq;
using PiesP.Korean;

internal static class CompatibilityTests
{
    private static void Main()
    {
        KoreanOptions();
        KnownTranslationItems();
        const string diagnostic = "Exception: Attempting to use an invalid operation handle";
        Require(Compatibility.IsSarronaLookupFailure(3844657455, false, diagnostic), "Observed loading failure");
        Require(!Compatibility.IsSarronaLookupFailure(3844657455, true, diagnostic), "Active mod");
        Require(!Compatibility.IsSarronaLookupFailure(3844657455, false, "Unapproved"), "Unrelated refusal");
        Require(!Compatibility.IsSarronaLookupFailure(3844657455, false, null), "Disabled mod");
        Require(!Compatibility.IsSarronaLookupFailure(1, false, diagnostic), "Different mod");
        ExistingTranslations();
        Coverage();
        Console.WriteLine("Compatibility tests passed.");
    }

    private static void KoreanOptions()
    {
        var other = new[] { ("en", "English"), ("ja", "日本語") };
        var added = Compatibility.EnsureKorean(other, out var duplicates);
        Require(duplicates == 0 && added.SequenceEqual(new[]
        {
            ("en", "English"), ("ja", "日本語"), ("ko", "한국어"),
        }), "An absent Korean option is appended after the existing languages");

        var existing = new[]
        {
            ("en", "English"), ("ko", "Korean from another mod"), ("ja", "日本語"),
            ("ko", " \t"), ("ko", "Second Korean option"),
        };
        var repaired = Compatibility.EnsureKorean(existing, out duplicates);
        Require(duplicates == 2 && repaired.SequenceEqual(new[]
        {
            ("en", "English"), ("ko", "Korean from another mod"), ("ja", "日本語"),
            ("ko", "한국어"), ("ko", "Second Korean option"),
        }), "Korean names are repaired in place without shifting or dropping duplicate options");

        var reapplied = Compatibility.EnsureKorean(repaired, out duplicates);
        Require(duplicates == 2 && reapplied.SequenceEqual(repaired),
            "Repeated application preserves all labels, positions and duplicate counts");
    }

    private static void KnownTranslationItems()
    {
        foreach (ulong id in new ulong[] { 3828896687, 3828891515, 3829266937 })
        {
            Require(Compatibility.IsBaseTranslation(id), $"Known Korean translation {id} is detected");
            Require(!Compatibility.IsBaseTranslation(id - 1), $"Neighboring Workshop ID {id - 1} is unrelated");
            Require(!Compatibility.IsBaseTranslation(id + 1), $"Neighboring Workshop ID {id + 1} is unrelated");
        }
        Require(!Compatibility.IsBaseTranslation(3863490224), "The mod's own Workshop ID is compatible");
        Require(!Compatibility.IsBaseTranslation(0), "A missing Workshop ID is not classified as a conflict");
    }

    private static void ExistingTranslations()
    {
        const string english = "<b>{0}</b>";
        const string external = "<b>external wording {0}</b>";
        var translation = Catalog.Rows[("Example", "demo")];
        Require(translation == "<b>sample {0}</b>", "Generated catalog supplies the synthetic translation");
        Require(!Compatibility.Preserve(external, english, translation, false),
            "The initial application can replace a nonempty value for an owned row");
        Require(Compatibility.Preserve(external, english, translation, true),
            "Reapplication preserves a distinct external translation");
        Require(!Compatibility.Preserve(english, english, translation, true),
            "Reapplication translates the English fallback in an owned row");
        Require(!Compatibility.Preserve(translation, english, translation, true),
            "Reapplication does not count the mod's own translation as external");
        Require(Compatibility.Preserve(external, english, null, false),
            "An unowned external translation survives initial application");
        Require(Compatibility.Preserve(english, english, null, false),
            "An unowned nonempty value survives even when it equals the English source");
        Require(!Compatibility.Preserve(" \t", english, null, true),
            "An unowned whitespace-only value is not preserved");
        Require(!Compatibility.Preserve(null, english, translation, true),
            "A missing owned value is eligible for translation");
    }

    private static void Coverage()
    {
        Require(Compatibility.Complete(0, 0, 0, 0), "Empty coverage can be complete");
        Require(Compatibility.Complete(2, 1, 3, 0), "Translated and preserved rows count toward coverage");
        Require(!Compatibility.Complete(2, 0, 3, 0), "Missing rows fail coverage");
        Require(!Compatibility.Complete(3, 1, 3, 0), "Excess rows fail coverage");
        Require(!Compatibility.Complete(2, 1, 3, 1), "Failed rows prevent completion");
    }

    private static void Require(bool condition, string message)
    {
        if (!condition)
            throw new InvalidOperationException(message);
    }
}
