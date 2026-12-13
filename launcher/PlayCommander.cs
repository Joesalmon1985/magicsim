// Commander AI Lab launcher: pick one of the four core-combat-pod-v1 precons and play it in the
// XMage client against the other three, each piloted by the Generalist Combat Agent (no LLM).
// Build with launcher\build.cmd (uses the C# compiler that ships with Windows). The exe must sit
// in the repository root next to lab.cmd.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text.RegularExpressions;
using System.Windows.Forms;

static class PlayCommander
{
    static readonly string[][] Decks = {
        new[] { "pantlaza", "Pantlaza, Sun-Favored", "Veloci-Ramp-Tor - green/red/white Dinosaur ramp" },
        new[] { "lathril",  "Lathril, Blade of the Elves", "Elven Empire - black/green Elf swarm" },
        new[] { "wilhelt",  "Wilhelt, the Rotcleaver", "Undead Unleashed - blue/black Zombies" },
        new[] { "eowyn",    "Éowyn, Shieldmaiden", "Riders of Rohan - white/blue/red Humans" },
    };

    [STAThread]
    static void Main()
    {
        Application.EnableVisualStyles();
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string lab = Path.Combine(root, "lab.cmd");
        if (!File.Exists(lab) || !Directory.Exists(Path.Combine(root, ".venv")))
        {
            MessageBox.Show("Put this program in the Commander AI Lab folder (next to lab.cmd) and run scripts\\setup.ps1 once.",
                "Commander AI Lab", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }

        var form = new Form {
            Text = "Commander AI Lab - choose your precon",
            FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false,
            StartPosition = FormStartPosition.CenterScreen, ClientSize = new Size(520, 400),
            Font = new Font("Segoe UI", 10f)
        };
        var intro = new Label {
            Text = "Pick the deck you will play. The other three precons are piloted by the Generalist AI (no Claude, no tokens).",
            Location = new Point(16, 12), Size = new Size(488, 44)
        };
        form.Controls.Add(intro);
        var nameLabel = new Label { Text = "Your name:", Location = new Point(16, 64), AutoSize = true };
        var nameBox = new TextBox { Text = "Joe", Location = new Point(110, 61), Width = 160 };
        form.Controls.Add(nameLabel);
        form.Controls.Add(nameBox);

        for (int i = 0; i < Decks.Length; i++)
        {
            string[] d = Decks[i];
            var b = new Button {
                Text = d[1] + "\n" + d[2], Tag = d[0],
                Location = new Point(16, 100 + i * 70), Size = new Size(488, 60),
                TextAlign = ContentAlignment.MiddleLeft
            };
            b.Click += (s, e) => {
                string name = nameBox.Text.Trim();
                if (!Regex.IsMatch(name, "^[A-Za-z0-9_]{3,14}$"))
                {
                    MessageBox.Show("Names need 3-14 letters, digits or underscores (an XMage rule).", "Commander AI Lab");
                    return;
                }
                string args = "/k \"\"" + lab + "\" play --deck " + (string)((Button)s).Tag + " --name " + name + "\"";
                Process.Start(new ProcessStartInfo("cmd.exe", args) { WorkingDirectory = root, UseShellExecute = true });
                form.Close();
            };
            form.Controls.Add(b);
        }
        Application.Run(form);
    }
}
