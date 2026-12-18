# Windows build

Use a writable checkout on Windows x64. The app writes NAM-Library beside the checkout.

## Desktop
Run Build.cmd with the .NET Framework 4.x C# compiler installed. Start PORKTONES.exe.
The --check argument writes a project scan to check.txt without starting training.

## VST3 host
Install Visual Studio with the C++ desktop workload, CMake 3.22+ and a separate JUCE source checkout (tested host uses JUCE 8.0.12). Use the appropriate JUCE licence for your build.

    cmake -S . -B build -A x64 -DJUCE_DIR="C:/path/to/JUCE"
    cmake --build build --config Release --target ToneProbe

The build places ToneProbe.exe beside PORKTONES.exe. Install and authorize STL ToneHub and NeuralAmpModeler VST3 under the standard system VST3 directory. The NAM state writer targets plug-in version 0.7.13.

## Training
Install Python 3.13 in the default per-user location. Install CUDA-enabled PyTorch for your NVIDIA driver into that interpreter, then run these commands with the same Python.

    python -m pip install -r requirements.txt
    python -m unittest -v
    python -c "import torch; print(torch.cuda.is_available())"

The last command should print True. An existing .deps directory beside the checkout takes precedence over packages in the interpreter.

## Local audio
Supply six different mono 24-bit PCM guitar DI WAVs at 48 kHz. Provide at least 18 active seconds per file, except the fourth which needs 11. Use separate takes to avoid overlapping evaluation passages.

    python prepare_audio.py a.wav b.wav c.wav d.wav e.wav f.wav

Keep stim.wav and stim.sha256 together locally. The audio preparation command refuses to overwrite either file. Use the same pair when comparing training runs. See Guide.txt for the controls.
