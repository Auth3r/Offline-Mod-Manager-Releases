# WebView2 SDK

Microsoft.Web.WebView2 **1.0.4370.26**, obtained from the [official NuGet package](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.4370.26).

These three files match the official package byte for byte. The managed assemblies are the lib/net462 builds, compatible with the launcher's .NET Framework 4.8 target; the loader is build/native/x64/WebView2Loader.dll. All three carry a valid Microsoft Corporation Authenticode signature (checked on 2026-12-04). The original Microsoft license is preserved in LICENSE.txt.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| Microsoft.Web.WebView2.Core.dll | 703328 | 43319abb99f77a74cc7e05c987e8e3dc9029bfd95bb2bbb9eef61c4976998313 |
| Microsoft.Web.WebView2.WinForms.dll | 38752 | ad7fa76950f997368c17e8cc83cbaa2e75f8f9b4e66ad793ced7db82cb66caec |
| WebView2Loader.dll | 195424 | 37996d81f0f3a13e93549f74f722fce25d70b00e93e4a470c34b75d7231bfd1d |

Only Core, WinForms and the x64 loader are included. WPF, other architectures and the WebView2 Runtime are omitted. The launcher uses the separately installed Microsoft Edge WebView2 Runtime; if unavailable it retains the classic WinForms interface. No package build scripts or executables were run.

Official package URL: [microsoft.web.webview2.1.0.4370.26.nupkg](https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.4370.26/microsoft.web.webview2.1.0.4370.26.nupkg). Package SHA-256: 1c0dacac84b70109b3fd42f90c53a0ba942abc3a87590d7a4e0ccd86e4a06cf4. The package download and comparison report are local evidence only.
