using System.Drawing;
using System.IO;
using System.Text.Json;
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
    private readonly IReadOnlyDictionary<string, FeatureInfo> _featureInfo;
    private readonly TableLayoutPanel _root;

    /// <summary>窗口尺寸偏好，按 96 DPI 逻辑像素存在授权目录里，跨进程/跨会话保留。</summary>
    private sealed class UiState
    {
        public int StatusWidth { get; set; }
        public int StatusHeight { get; set; }
    }

    private const string UiStateFileName = "ui-state.json";

    /// <summary>本次窗口里是否成功激活/续期过。</summary>
    public bool LicenseChanged { get; private set; }

    public LicenseStatusForm(LicenseClient client, string productTitle,
        IEnumerable<string>? allFeatures = null, string contact = "",
        IReadOnlyDictionary<string, FeatureInfo>? featureInfo = null)
    {
        _client = client;
        _title = productTitle;
        _contact = contact ?? "";
        _allFeatures = (allFeatures ?? Array.Empty<string>()).ToList();
        _featureInfo = featureInfo ?? new Dictionary<string, FeatureInfo>();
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
        // 顺序很重要：先 AutoScaleDimensions 再 AutoScaleMode，反了就不会缩放
        AutoScaleDimensions = new SizeF(96F, 96F);
        AutoScaleMode = AutoScaleMode.Dpi;
        // 允许用户自由调整大小；最小尺寸防止被拖扁，尺寸在 OnLoad 里按 DPI 换算
        FormBorderStyle = FormBorderStyle.Sizable;
        MaximizeBox = true;
        MinimumSize = new Size(720, 620);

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
        _root = root;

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
        _features.Columns.Add("说明", 220);
        _features.Columns.Add("状态", 80);
        _features.Columns.Add("剩余", 100);
        _features.Columns.Add("到期", 110);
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
                _featureInfo.TryGetValue(row.Feature, out var info);
                var item = new ListViewItem(info?.name ?? row.Feature);
                item.SubItems.Add(info?.description ?? "");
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
                _featureInfo.TryGetValue(feature, out var info);
                var item = new ListViewItem(info?.name ?? feature);
                item.SubItems.Add(info?.description ?? "");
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
            LicenseChanged = true;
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

    protected override void OnLoad(EventArgs e)
    {
        base.OnLoad(e);
        // MinimumSize 按当前屏幕 DPI 换算，96 DPI 下就是 720x620
        var scale = DeviceDpi / 96f;
        MinimumSize = new Size((int)(720 * scale), (int)(620 * scale));
        if (LoadSavedSize() is { } saved)
        {
            var area = Screen.FromControl(this).WorkingArea;
            ClientSize = new Size(
                Math.Clamp((int)(saved.Width * scale), MinimumSize.Width, Math.Max(MinimumSize.Width, area.Width)),
                Math.Clamp((int)(saved.Height * scale), MinimumSize.Height, Math.Max(MinimumSize.Height, area.Height)));
        }
        ApplyTextWrapWidth();
    }

    protected override void OnResize(EventArgs e)
    {
        base.OnResize(e);
        ApplyTextWrapWidth();
    }

    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        if (WindowState == FormWindowState.Normal)
            SaveSize();
        base.OnFormClosing(e);
    }

    private string UiStatePath => Path.Combine(_client.LicenseDirectory, UiStateFileName);

    private Size? LoadSavedSize()
    {
        try
        {
            var path = UiStatePath;
            if (!File.Exists(path))
                return null;
            var state = JsonSerializer.Deserialize<UiState>(File.ReadAllText(path));
            if (state is null || state.StatusWidth < 400 || state.StatusHeight < 320)
                return null;
            return new Size(state.StatusWidth, state.StatusHeight);
        }
        catch
        {
            // 配置损坏不影响授权流程，按默认尺寸打开
            return null;
        }
    }

    private void SaveSize()
    {
        try
        {
            var state = new UiState
            {
                StatusWidth = (int)Math.Round(ClientSize.Width * 96.0 / DeviceDpi),
                StatusHeight = (int)Math.Round(ClientSize.Height * 96.0 / DeviceDpi)
            };
            File.WriteAllText(UiStatePath, JsonSerializer.Serialize(state));
        }
        catch
        {
            // 写不了就下次再记，不打断关闭流程
        }
    }

    /// <summary>让说明文字随窗口宽度换行，而不是固定 680 像素。</summary>
    private void ApplyTextWrapWidth()
    {
        // 构造期间设置 ClientSize 也会触发 OnResize，此时字段尚未创建
        if (_status is null || _hint is null)
            return;
        var width = Math.Max(260, ClientSize.Width - 36);
        _status.MaximumSize = new Size(width, 0);
        _hint.MaximumSize = new Size(width, 0);
    }
}
