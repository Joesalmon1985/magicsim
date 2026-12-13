// Commander AI Lab launcher: pick your deck and three opponents (Bracket 2 precons and cEDH tournament lists),
// then play in the XMage client. Every opponent is piloted by the Generalist Combat Agent (GCA-001 code, no LLM).
// Build with launcher\build.cmd (uses the C# compiler that ships with Windows). The exe must sit in the
// repository root next to lab.cmd. Runs: lab play --deck <yours> --opponents <a,b,c> --name <you>.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Forms;

static class PlayCommander
{
    // short name, title, description, playable (false = cards missing from the pinned XMage)
    static readonly object[][] Decks = {
        new object[] { "pantlaza", "Pantlaza, Sun-Favored", "Precon (Bracket 2): Dinosaur ramp, G/R/W", true },
        new object[] { "lathril",  "Lathril, Blade of the Elves", "Precon (Bracket 2): Elf swarm, B/G", true },
        new object[] { "wilhelt",  "Wilhelt, the Rotcleaver", "Precon (Bracket 2): Zombies, U/B", true },
        new object[] { "eowyn",    "Éowyn, Shieldmaiden", "Precon (Bracket 2): Humans, W/U/R", true },
        new object[] { "bluefarm", "Blue Farm (Kraum + Tymna)", "cEDH: 1st, Tacoma cEDH Open 10K", true },
        new object[] { "kinnan",   "Kinnan, Bonder Prodigy", "cEDH: 1st, Bonfire Presents The Feast", true },
        new object[] { "sisay",    "Sisay, Weatherlight Captain", "cEDH: not playable yet (2 cards missing in XMage)", false },
        new object[] { "rogthras", "RogThras (Rograkh + Thrasios)", "cEDH: not playable yet (4 cards missing in XMage)", false },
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
            Text = "Commander AI Lab - choose your table",
            FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false,
            StartPosition = FormStartPosition.CenterScreen, ClientSize = new Size(820, 520),
            Font = new Font("Segoe UI", 9.5f)
        };
        form.Controls.Add(new Label {
            Text = "Pick your deck and exactly three opponents. Opponents are piloted by the Generalist AI (no Claude, no tokens). " +
                   "It plays cEDH decks as ordinary creature decks: it does not know their combos yet.",
            Location = new Point(16, 10), Size = new Size(790, 40)
        });
        form.Controls.Add(new Label { Text = "Your name:", Location = new Point(16, 58), AutoSize = true });
        var nameBox = new TextBox { Text = "Joe", Location = new Point(100, 55), Width = 160 };
        form.Controls.Add(nameBox);

        var mine = new GroupBox { Text = "Your deck", Location = new Point(16, 90), Size = new Size(390, 370) };
        var theirs = new GroupBox { Text = "Opponents (tick 3)", Location = new Point(414, 90), Size = new Size(390, 370) };
        form.Controls.Add(mine);
        form.Controls.Add(theirs);
        var radios = new List<RadioButton>();
        var boxes = new List<CheckBox>();
        var tips = new ToolTip();
        for (int i = 0; i < Decks.Length; i++)
        {
            object[] d = Decks[i];
            bool ok = (bool)d[3];
            string text = (string)d[1] + "\n    " + (string)d[2];
            var r = new RadioButton { Text = text, Tag = d[0], Enabled = ok, Location = new Point(12, 22 + i * 43), Size = new Size(370, 40) };
            var c = new CheckBox { Text = text, Tag = d[0], Enabled = ok, Location = new Point(12, 22 + i * 43), Size = new Size(370, 40) };
            if (!ok)
            {
                tips.SetToolTip(r, "See decks\\benchmark\\cedh-pod-v1\\README.md");
                tips.SetToolTip(c, "See decks\\benchmark\\cedh-pod-v1\\README.md");
            }
            radios.Add(r);
            boxes.Add(c);
            mine.Controls.Add(r);
            theirs.Controls.Add(c);
        }
        radios[5].Checked = true;   // Kinnan
        boxes[4].Checked = true;    // Blue Farm
        boxes[0].Checked = true;    // Pantlaza
        boxes[3].Checked = true;    // Eowyn

        var start = new Button { Text = "Start game", Location = new Point(660, 470), Size = new Size(144, 36) };
        start.Click += (s, e) => {
            string name = nameBox.Text.Trim();
            if (!Regex.IsMatch(name, "^[A-Za-z0-9_]{3,14}$"))
            {
                MessageBox.Show("Names need 3-14 letters, digits or underscores (an XMage rule).", "Commander AI Lab");
                return;
            }
            string deck = radios.Where(r => r.Checked).Select(r => (string)r.Tag).FirstOrDefault();
            var opps = boxes.Where(b => b.Checked && b.Enabled).Select(b => (string)b.Tag).ToList();
            if (deck == null) { MessageBox.Show("Pick your deck.", "Commander AI Lab"); return; }
            if (opps.Contains(deck)) { MessageBox.Show("Your deck can't also be an opponent.", "Commander AI Lab"); return; }
            if (opps.Count != 3) { MessageBox.Show("Tick exactly three opponents.", "Commander AI Lab"); return; }
            string args = "/k \"\"" + lab + "\" play --deck " + deck + " --opponents " + string.Join(",", opps) + " --name " + name + "\"";
            Process.Start(new ProcessStartInfo("cmd.exe", args) { WorkingDirectory = root, UseShellExecute = true });
            form.Close();
        };
        form.Controls.Add(start);
        form.AcceptButton = start;
        Application.Run(form);
    }
}
