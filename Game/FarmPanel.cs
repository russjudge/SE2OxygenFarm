using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Threading;
using Keen.Game2.Client.UI.TerminalScreen.ControlPanel;
using Keen.Game2.Client.UI.TerminalScreen.ControlPanel.Views;
using SE2Core;

namespace SE2OxygenFarm.Game;

/// <summary>What the selected farms are doing, on the terminal's Control page under the game's own settings. Shown while only farms are selected.</summary>
internal sealed class FarmPanel : UserControl
{
    private readonly BlockControlsScreen _screen;
    private readonly TextBlock _status = Text(18, FontWeight.SemiBold), _detail = Text(14, FontWeight.Normal);
    private readonly DispatcherTimer _timer;

    /// <summary>UI thread, as the game builds its view: puts the panel below the list of the block's own settings.</summary>
    public static void AddTo(BlockControlsScreen screen)
    {
        var scroll = (screen.Content as Panel)?.Children.OfType<ScrollViewer>().FirstOrDefault();
        if (scroll?.Content is not Control list)
        {
            Log.Write("The Control page is laid out differently than expected; the farm's status can't be shown.");
            return;
        }
        var panel = new FarmPanel(screen);
        if (list is Panel shared)
        {
            shared.Children.Add(panel);   // another plugin got here first
            return;
        }
        scroll.Content = null;
        var both = new StackPanel();
        both.Children.Add(list);
        both.Children.Add(panel);
        scroll.Content = both;
    }

    private FarmPanel(BlockControlsScreen screen)
    {
        _screen = screen;
        IsVisible = false;
        var title = Text(13, FontWeight.Bold);
        title.Text = "OXYGEN";
        var page = new StackPanel { Margin = new Thickness(0, 22, 0, 12), Spacing = 10, MaxWidth = 760, HorizontalAlignment = HorizontalAlignment.Left };
        page.Children.AddRange(new Control[] { title, _status, _detail });
        Content = page;

        _timer = new DispatcherTimer(TimeSpan.FromMilliseconds(250), DispatcherPriority.Background, (_, _) => Hooks.Panel.Run(Refresh));
        _timer.Stop();   // that constructor starts it
        AttachedToVisualTree += (_, _) => { _timer.Start(); Hooks.Panel.Run(Refresh); };
        DetachedFromVisualTree += (_, _) => { _timer.Stop(); FarmBoard.Selected = Array.Empty<object>(); };
    }

    /// <summary>The secure ids of the selected blocks if they are all farms.</summary>
    private object[] SelectedFarms()
    {
        if (_screen.DataContext is not ControlPanelViewModel vm || vm.BlockTerminalSelection is not { Count: > 0 } picked)
            return [];
        var ids = new List<object>();
        foreach (var p in picked)
        {
            if (p is not ControlPanelEntityViewModel block || block.VisualsDetailModel?.BlockDefinition is not { } d || !FarmBlock.IsFarm(d.Guid))
                return [];
            ids.Add(block.Model.EntityId);
        }
        return ids.ToArray();
    }

    private void Refresh()
    {
        var selected = SelectedFarms();
        if (!selected.SequenceEqual(FarmBoard.Selected))
            FarmBoard.Selected = selected;
        IsVisible = selected.Length > 0;
        if (selected.Length == 0)
            return;
        var found = FarmBoard.Found;
        var views = selected.Select(k => found.GetValueOrDefault(k)).OfType<FarmView>().ToList();
        if (Sessions.Server == null)
            (_status.Text, _detail.Text) = ("Only the host can see what this farm is doing.", "");
        else if (views.Count == 0)
            (_status.Text, _detail.Text) = ("Waiting for the farm...", "");
        else if (views.Count == 1)
            (_status.Text, _detail.Text) = (views[0].Status, views[0].Detail);
        else
            (_status.Text, _detail.Text) = ($"{views.Count} farms", string.Join("\n", views.GroupBy(v => v.Status).Select(g => $"{g.Count()} x {g.Key}")));
    }

    private static TextBlock Text(double size, FontWeight weight) => new() { FontSize = size, FontWeight = weight, Foreground = Brushes.White, TextWrapping = TextWrapping.Wrap };
}
