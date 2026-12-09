using System.Drawing;
using System.Windows.Forms;
using LicenseCore;

namespace LicenseCore.WinForms;

/// <summary>Standalone license status viewer: features, identity code, renew token.</summary>
public sealed class LicenseStatusForm : Form
{
    private readonly LicenseClient _client;
    private readonly string _title;
    private readonly string _contact;
    private readonly Label _status;
    private readonly ListView _features;
    private readonly TextBox _identity;
    private readonly TextBox _token;
    private readonly Label _hint;
    private readonly IReadOnlyList<string> _allFeatures;

    public LicenseStatusForm(LicenseClient client, string productTitle,
        IEnumerable<string>? allFeatures = null, string contact = "")
    {
        _client = client;
        _title = productTitle;
        _contact = contact ?? "";
        _allFeatures = (allFeatures ?? Array.Empty<string>()).ToList();
        Text = productTitle + " - 授权状态";
        StartPosition = FormStartPosition.CenterScreen;
        MinimizeBox = true;
        ShowInTaskbar = true;
        try
        {
            Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        }
        catch
        {
            // 单文件/特殊宿主取不到图标时保留默认图标
        }
        ClientSize = new Size(720, 620);
        Font = new Font("Microsoft YaHei UI", 9F);

        var root = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            Padding = new Padding(18),
            ColumnCount = 1,
            RowCount = 12
        };
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // heading
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // contact
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // status
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 30F)); // feature list
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // identity label
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 20F)); // identity box
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // copy
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // token label
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 24F)); // token box
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // paste
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // buttons
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // hint
        Controls.Add(root);

        root.Controls.Add(new Label
        {
            Text = productTitle,
            AutoSize = true,
            Font = new Font("Microsoft YaHei UI", 15F, FontStyle.Bold),
            Margin = new Padding(0, 0, 0, 4)
        });
        root.Controls.Add(new Label
        {
            Text = string.IsNullOrWhiteSpace(_contact)
                ? "" : "您联系厂家的方式：" + _contact,
            AutoSize = true,
            ForeColor = Color.FromArgb(0, 90, 160),
            Margin = new Padding(0, 0, 0, 6)
        });

        _status = new Label
        {
            AutoSize = true,
            MaximumSize = new Size(680, 0),
            ForeColor = Color.FromArgb(51, 51, 51),
            Margin = new Padding(0, 0, 0, 6)
        };
        root.Controls.Add(_status);

        _features = new ListView
        {
            Dock = DockStyle.Fill,
            View = View.Details,
            FullRowSelect = true,
            GridLines = true,
            HeaderStyle = ColumnHeaderStyle.Nonclickable
        };
        _features.Columns.Add("功能", 180);
        _features.Columns.Add("状态", 110);
        _features.Columns.Add("剩余", 120);
        _features.Columns.Add("到期", 150);
        root.Controls.Add(_features);

        root.Controls.Add(new Label
        {
            Text = "身份码（要加买功能，把这一串发给厂商）：",
            AutoSize = true,
            Margin = new Padding(0, 8, 0, 4)
        });
        _identity = new TextBox
        {
            Dock = DockStyle.Fill,
            Multiline = true,
            ReadOnly = true,
            ScrollBars = ScrollBars.Vertical,
            WordWrap = true,
            Font = new Font("Consolas", 10.5F)
        };
        root.Controls.Add(_identity);

        var copy = new Button { Text = "复制身份码", AutoSize = true, Anchor = AnchorStyles.Right };
        copy.Click += (_, _) => CopyIdentity();
        root.Controls.Add(copy);

        root.Controls.Add(new Label
        {
            Text = "粘贴新的授权码：",
            AutoSize = true,
            Margin = new Padding(0, 4, 0, 4)
        });
        _token = new TextBox
        {
            Dock = DockStyle.Fill,
            Multiline = true,
            ScrollBars = ScrollBars.Vertical,
            WordWrap = true,
            Font = new Font("Consolas", 10.5F)
        };
        root.Controls.Add(_token);

        var paste = new Button { Text = "粘贴", Width = 90, Height = 28, Anchor = AnchorStyles.Right };
        paste.Click += (_, _) => PasteToken();
        root.Controls.Add(paste);

        var buttons = new FlowLayoutPanel
        {
            AutoSize = true,
            Dock = DockStyle.Fill,
            FlowDirection = FlowDirection.LeftToRight,
            Margin = new Padding(0, 4, 0, 4)
        };
        var activate = new Button { Text = "激活", Width = 96, Height = 30 };
        activate.Click += (_, _) => ActivateLicense();
        var close = new Button { Text = "关闭", Width = 90, Height = 30 };
        close.Click += (_, _) => Close();
        buttons.Controls.Add(activate);
        buttons.Controls.Add(close);
        root.Controls.Add(buttons);

        _hint = new Label
        {
            AutoSize = true,
            MaximumSize = new Size(680, 0),
            ForeColor = Color.Gray,
            Text = "授权文件：" + client.LicenseDirectory,
            Margin = new Padding(0, 4, 0, 0)
        };
        root.Controls.Add(_hint);

        RefreshStatus();
    }

    private void RefreshStatus()
    {
        _status.Text = LicenseFacts.StatusLine(_client);
        _identity.Text = _client.IdentityCode();
        _features.Items.Clear();
        if (_client.Current is { } entitlement)
        {
            foreach (var row in LicenseFacts.Rows(entitlement, _allFeatures, _client.EffectiveNow))
            {
                var item = new ListViewItem(row.Feature);
                item.SubItems.Add(row.Status);
                item.SubItems.Add(row.Remaining);
                item.SubItems.Add(row.Expiry);
                _features.Items.Add(item);
            }
        }
        else
        {
            foreach (var feature in _allFeatures
                         .Where(name => !string.Equals(name, "core",
                             StringComparison.OrdinalIgnoreCase))
                         .Distinct(StringComparer.OrdinalIgnoreCase)
                         .OrderBy(name => name, StringComparer.OrdinalIgnoreCase))
            {
                var item = new ListViewItem(feature);
                item.SubItems.Add("未开通");
                item.SubItems.Add("-");
                item.SubItems.Add("-");
                _features.Items.Add(item);
            }
        }
    }

    private void CopyIdentity()
    {
        try
        {
            Clipboard.SetText(_identity.Text);
            _hint.Text = "身份码已复制。";
        }
        catch (Exception error)
        {
            MessageBox.Show(this, "复制失败：" + error.Message, "复制身份码",
                MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }

    private void PasteToken()
    {
        try
        {
            _token.Text = Clipboard.GetText().Trim();
            _hint.Text = "已粘贴授权码。";
        }
        catch (Exception error)
        {
            _hint.Text = "粘贴失败：" + error.Message;
        }
    }

    private void ActivateLicense()
    {
        var token = _token.Text.Trim();
        if (token.Length == 0)
        {
            _hint.Text = "先把新的授权码粘贴进来。";
            return;
        }
        try
        {
            _client.Activate(token);
            RefreshStatus();
            _hint.Text = "激活成功。";
            MessageBox.Show(this, LicenseFacts.Describe(_client.Current!),
                "激活成功", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }
        catch (LicenseException error)
        {
            _hint.Text = "激活失败：" + error.Message;
        }
        catch (Exception error)
        {
            _hint.Text = "激活失败：" + error.Message;
        }
    }
}
