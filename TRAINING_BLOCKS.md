# Time-boxed training blocks

From an installed PORKTONES checkout on Windows, using the same Python and dependencies as the app:

```powershell
python .\training_block.py plan --project "C:\path\your-project.rpp" --preset "Exact preset name" --minutes 45
```

Repeat `--preset` to queue more names or pass the exact scan key when a name is ambiguous. The minutes cover the entire queue. The default is 5,000 updates per preset and seed 19. Use `run` instead of `plan` for a manual run. Do not run a block alongside desktop training.

To prepare an import for tomorrow at 7 p.m. local time:

```powershell
$at = (Get-Date).Date.AddDays(1).AddHours(19).ToString('s')
python .\training_block.py schedule --project "C:\path\your-project.rpp" --preset "Exact preset name" --at $at --minutes 45 --xml ".\PORKTONES-block.xml"
```

This only writes an XML file. To arm it, use **Import Task** in Windows Task Scheduler and verify the next run time. The user must be logged in and the PC awake and on AC. No wake, catch-up run, or automatic resume is configured. Do not commit the XML; it contains local paths and the Windows task account.

Runs report to `TrainingBlocks/<run>/summary.json`, with a worker log per preset. Results are review-only and never promoted to the live NAM library. This runner uses the installed engine's existing stimulus and does not import external data.
