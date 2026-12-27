using System;

namespace PiesP.Korean
{
    internal static class Compatibility
    {
        // The game resolves selections by array index. Never reorder existing slots.
        internal static (string, string)[] EnsureKorean((string, string)[] options, out int duplicates)
        {
            int count = 0;
            for (int i = 0; i < options.Length; i++)
            {
                if (options[i].Item1 != "ko") continue;
                count++;
                if (string.IsNullOrWhiteSpace(options[i].Item2))
                    options[i] = ("ko", "한국어");
            }
            duplicates = Math.Max(0, count - 1);
            if (count == 0)
            {
                Array.Resize(ref options, options.Length + 1);
                options[options.Length - 1] = ("ko", "한국어");
            }
            return options;
        }

        // Display names overlap with unrelated translation packs.
        internal static bool IsBaseTranslation(ulong workshopId) =>
            workshopId == 3828896687UL || workshopId == 3828891515UL || workshopId == 3829266937UL;

        internal static bool IsSarronaLookupFailure(ulong workshopId, bool running, string error) =>
            workshopId == 3844657455UL && !running &&
            error?.IndexOf("Attempting to use an invalid operation handle", StringComparison.Ordinal) >= 0;

        internal const float TimeoutSeconds = 10f;

        internal static bool Preserve(string current, string english, string translation, bool reapplied) =>
            !string.IsNullOrWhiteSpace(current) &&
            (translation == null || (reapplied && current != english && current != translation));

        internal static bool Complete(int translated, int preserved, int expected, int failures) =>
            failures == 0 && translated + preserved == expected;
    }
}
