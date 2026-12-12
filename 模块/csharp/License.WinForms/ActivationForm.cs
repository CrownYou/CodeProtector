using System.Drawing;
using System.Windows.Forms;
using LicenseCore;

namespace LicenseCore.WinForms;

/// <summary>
/// Activation dialog, modelled after the Python gate window:
/// big title, identity code, token box, free-trial button and exit.
/// </summary>
public sealed class ActivationForm : Form
{
    private readonly LicenseClient _client;
    private readonly string _title;
    private readonly string _contact;
    private readonly Label _status;
    private readonly TableLayoutPanel _root;
    private readonly TextBox _identity;
    private readonly TextBox _token;
    private readonly Label _path;

    public ActivationForm(LicenseClient client, string productTitle,
        string contact = "")
    {
        _client = client;
        _title = productTitle;
        _contact = contact ?? "";
        Text = productTitle + " - 激活";
        StartPosition = FormStartPosition.CenterScreen;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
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
        ClientSize = new Size(680, 560);
        Font = new Font("Microsoft YaHei UI", 9F);
        // 顺序很重要：先 AutoScaleDimensions 再 AutoScaleMode
        AutoScaleDimensions = new SizeF(96F, 96F);
        AutoScaleMode = AutoScaleMode.Dpi;

        var root = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            Padding = new Padding(18),
            ColumnCount = 1,
            RowCount = 12
        };
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // heading
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // subtitle
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // contact
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // identity label
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 34F)); // identity box
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // copy button
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // token label
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 40F)); // token box
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // paste button
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // status
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // buttons
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));   // path
        Controls.Add(root);
        _root = root;

        root.Controls.Add(new Label
        {
            Text = productTitle + " 还没有激活",
            AutoSize = true,
            Font = new Font("Microsoft YaHei UI", 15F, FontStyle.Bold),
            Margin = new Padding(0, 2, 0, 2)
        });
        root.Controls.Add(new Label
        {
            Text = "免费功能可以直接体验；收费功能需要授权码。",
            AutoSize = true,
            ForeColor = Color.FromArgb(85, 85, 85),
            Margin = new Padding(0, 0, 0, 10)
        });
        root.Controls.Add(new Label
        {
            Text = string.IsNullOrWhiteSpace(_contact)
                ? "" : "您联系厂家的方式：" + _contact,
            AutoSize = true,
            ForeColor = Color.FromArgb(0, 90, 160),
            Margin = new Padding(0, 0, 0, 8)
        });

        root.Controls.Add(new Label
        {
            Text = "身份码（复制这一串发给厂商）：",
            AutoSize = true,
            Margin = new Padding(0, 2, 0, 4)
        });
        _identity = new TextBox
        {
            Dock = DockStyle.Fill,
            Multiline = true,
            ReadOnly = true,
            ScrollBars = ScrollBars.Vertical,
            WordWrap = true,
            Font = new Font("Consolas", 10.5F),
            Text = client.IdentityCode()
        };
        root.Controls.Add(_identity);

        var copy = new Button
        {
            Text = "复制身份码",
            AutoSize = true,
            Anchor = AnchorStyles.Right
        };
        copy.Click += (_, _) => CopyIdentity();
        root.Controls.Add(copy);

        root.Controls.Add(new Label
        {
            Text = "粘贴授权码：",
            AutoSize = true,
            Margin = new Padding(0, 10, 0, 4)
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

        _status = new Label
        {
            AutoSize = true,
            MaximumSize = new Size(640, 0),
            ForeColor = Color.FromArgb(176, 0, 0),
            Text = string.IsNullOrWhiteSpace(client.Status.Message)
                ? "尚未激活" : client.Status.Message,
            Margin = new Padding(0, 4, 0, 4)
        };
        root.Controls.Add(_status);

        var buttons = new FlowLayoutPanel
        {
            AutoSize = true,
            Dock = DockStyle.Fill,
            FlowDirection = FlowDirection.LeftToRight,
            Margin = new Padding(0, 4, 0, 4)
        };
        var activate = new Button { Text = "激活", Width = 96, Height = 30 };
        activate.Click += (_, _) => ActivateLicense();
        var free = new Button
        {
            Text = "不激活，只体验免费功能",
            Width = 210,
            Height = 30
        };
        free.Click += (_, _) =>
        {
            DialogResult = DialogResult.No;
            Close();
        };
        var close = new Button
        {
            Text = "退出",
            Width = 90,
            Height = 30,
            DialogResult = DialogResult.Cancel
        };
        buttons.Controls.Add(activate);
        buttons.Controls.Add(free);
        buttons.Controls.Add(close);
        root.Controls.Add(buttons);

        _path = new Label
        {
            AutoSize = false,
            AutoEllipsis = true,
            Dock = DockStyle.Fill,
            Height = 20,
            ForeColor = Color.Gray,
            Text = "授权文件：" + client.LicenseDirectory,
            Margin = new Padding(0, 6, 0, 0)
        };
        root.Controls.Add(_path);

        CancelButton = close;
        Shown += (_, _) => _token.Focus();
    }

    private void CopyIdentity()
    {
        try
        {
            Clipboard.SetText(_identity.Text);
            _status.ForeColor = Color.FromArgb(10, 90, 10);
            _status.Text = "身份码已复制。";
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
            _status.ForeColor = Color.FromArgb(10, 90, 10);
            _status.Text = "已粘贴授权码。";
        }
        catch (Exception error)
        {
            _status.Text = "粘贴失败：" + error.Message;
        }
    }

    private void ActivateLicense()
    {
        var token = _token.Text.Trim();
        if (token.Length == 0)
        {
            _status.Text = "先把授权码粘贴进来。";
            return;
        }
        try
        {
            _client.Activate(token);
            _status.ForeColor = Color.FromArgb(10, 90, 10);
            _status.Text = _client.Status.Message;
            MessageBox.Show(this, LicenseFacts.Describe(_client.Current!),
                "激活成功", MessageBoxButtons.OK, MessageBoxIcon.Information);
            DialogResult = DialogResult.OK;
            Close();
        }
        catch (LicenseException error)
        {
            _status.ForeColor = Color.FromArgb(176, 0, 0);
            _status.Text = "激活失败：" + error.Message;
        }
        catch (Exception error)
        {
            _status.ForeColor = Color.FromArgb(176, 0, 0);
            _status.Text = "激活失败：" + error.Message;
        }
    }
}
