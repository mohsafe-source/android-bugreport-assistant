# Android Bug Report Assistant

A Python desktop application that helps mobile-device technicians collect Android bug reports, filter relevant system-log evidence, apply preliminary rule-based checks, and prepare privacy-masked diagnostic excerpts for further investigation.

> **Academic project:** AI-Assisted Mobile Device Fault Diagnosis Using System Bug Reports Analysis  
> **Implementation status:** Research prototype — Python, Tkinter, and Android Debug Bridge (ADB).

## Overview

Android bug reports contain a large amount of system information. Finding the entries relevant to a specific device fault can be time-consuming, especially during mobile repair and troubleshooting.

Android Bug Report Assistant provides a workflow for collecting or loading a bug report, narrowing the available log information by fault category and severity, checking selected patterns against a predefined rule set, and generating a structured diagnostic prompt.

The application is designed as a **decision-support prototype**. It helps organize evidence and suggest areas for investigation; it does not independently confirm the root cause of a fault.

## Features

- **ADB device detection:** detects an authorized Android device and displays its model and Android version.
- **Bug report extraction:** collects a report from a connected device using ADB.
- **Offline report analysis:** loads an existing ZIP or plain-text report.
- **Category-based log filtering:** supports Camera, Network, Bluetooth, SIM, Audio, Reboot, and Battery categories.
- **Severity-aware filtering:** prioritizes warning and higher-severity entries and retains selected critical events, including fatal exceptions, ANRs, watchdog events, and native crashes.
- **Rule-based preliminary analysis:** matches selected log patterns against predefined diagnostic rules and lists possible causes and suggested checks.
- **Sensitive-data masking:** masks selected patterns such as email addresses, MAC addresses, IP addresses, serial numbers, IMEI-like values, phone numbers, and certain storage paths in the filtered excerpt.
- **Prompt generation:** prepares an Arabic prompt containing the problem description, preliminary findings, and filtered log excerpts for optional review by an external AI assistant.
- **Local text export:** saves the generated prompt beside the source report as a `_message.txt` file.

## Workflow

```text
 Android Device (USB Debugging)       Existing ZIP / TXT Report
                |                                  |
                v                                  v
             ADB Extraction                 Load Existing Report
                |                                  |
                +----------------+-----------------+
                                 |
                                 v
                       Report Text Extraction
                                 |
                                 v
                       Category / Severity Filter
                                 |
                                 v
                         Sensitive-Data Masking
                                 |
                                 v
                       Predefined Rule Matching
                                 |
                                 v
                      Findings + Log Excerpts
                                 |
                                 v
                       Diagnostic Prompt Export
                                 |
                                 v
                    Manual Review / External AI
```

## Supported Fault Categories

| Category | Example indicators |
|---|---|
| Camera | Camera service, Camera HAL, camera permissions and connection errors |
| Network | Wi-Fi, DHCP, network validation and connectivity events |
| Bluetooth | Bluetooth service and initialization errors |
| SIM | Telephony, Radio Interface Layer (RIL), and SIM-state events |
| Audio | AudioFlinger, audio services, PCM and mixer errors |
| Reboot | Watchdog, kernel panic, reboot and boot-reason indicators |
| Battery | Battery, charging and thermal events |

Selected general events — such as fatal exceptions, Application Not Responding (ANR) events, and native crashes — may also be retained during filtering.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3 | Application logic and text processing |
| Tkinter / ttk | Desktop graphical user interface |
| Android Debug Bridge (ADB) | Device detection and bug report extraction |
| Python standard library | ZIP handling, regular expressions, threading, subprocesses, file operations and timestamps |

The current source file uses Python standard-library modules; no third-party Python packages are required.

## Requirements

1. **Python 3**
2. **Tkinter**, which is included with many Python desktop installations. Some Linux distributions package it separately.
3. **Android SDK Platform-Tools**, which provides the `adb` executable.
4. For device extraction: an Android phone, a USB data cable, USB debugging enabled, and authorization of the connected computer.

Verify the installations:

```bash
python --version
adb version
adb devices
```

Depending on your operating system, you may need to use `python3` instead of `python`.

## Installation

Clone the repository and enter the project directory:

```bash
git clone https://github.com/mohsafe-source/android-bugreport-assistant.git
cd android-bugreport-assistant
```

No additional Python package installation is required for the current implementation.

## Running the Application

Start the application:

```bash
python BugReport_Assistant.py
```

On systems where Python 3 is invoked as `python3`:

```bash
python3 BugReport_Assistant.py
```

The application creates a local `reports/` directory for collected reports.

## Usage

### 1. Extract a Bug Report from a Device

1. Enable **Developer options** and **USB debugging** on the Android device.
2. Connect the device to your computer using a USB data cable.
3. Accept the USB debugging authorization prompt on the phone.
4. Confirm that the device is listed by running `adb devices`.
5. Launch the application.
6. Wait until the connected device is detected and shown as ready.
7. Select **EXTRACT BUG REPORT**.
8. The application saves the report in the local `reports/` directory and starts analysis using the selected fault category.

A report can also be collected manually from a terminal:

```bash
adb bugreport bugreport.zip
```

### 2. Analyze an Existing Report

1. Launch the application.
2. Select the relevant fault category.
3. Enter a short description of the reported problem.
4. Select **ANALYZE FILE...**.
5. Choose a bug report in ZIP or plain-text format.
6. Review the filtered log output and any preliminary rule matches.

### 3. Export the Diagnostic Prompt

After analysis, the application creates a text file with the source report's filename and the suffix `_message.txt`.

Select **COPY FOR CHATGPT** to copy the generated prompt to the clipboard. The prompt is written in Arabic and asks the reviewing assistant to distinguish evidence-supported possibilities from unsupported assumptions.

Review the generated content before sharing it with any external service.

## Understanding the Analysis Results

The application uses two main stages:

1. **Log filtering:** selects log entries associated with the chosen fault category and severity, while retaining selected critical events.
2. **Rule matching:** searches the filtered excerpt for predefined patterns and ranks matching indicators using simple rule weights and match counts.

A rule match is an **investigation lead**, not proof of a defective component. A missing match does not prove that the device is healthy; the relevant event may be absent, recorded in another format, or outside the current rule set.

Always correlate the extracted evidence with the reported symptoms and practical software and hardware tests.

## Privacy and Data Handling

Bug reports can contain personal information and device identifiers. The application applies pattern-based masking to selected data types in the filtered excerpt before that excerpt is displayed or included in the generated prompt.

**Important privacy limitations:**

- Masking is pattern-based and cannot guarantee complete anonymization.
- Some sensitive values or formats may not be recognized.
- The masking step applies to the filtered excerpt; it does not sanitize or rewrite the original bug report.
- Inspect generated files and excerpts before sharing them with another person or an external AI service.

Treat original bug reports as potentially sensitive diagnostic data.

## Current Scope and Limitations

This repository contains a single-file Python/Tkinter research prototype. Its current analysis is based on predefined regular-expression filters and rules.

- The current implementation does **not** contain a trained machine-learning model.
- It does **not** perform autonomous AI diagnosis or directly call an AI API.
- It prepares evidence and a prompt that can optionally be reviewed using an external AI assistant.
- Its filtering depends on a recognized Android log-line format; relevant evidence in other formats may be missed.
- Rule coverage is limited to the patterns currently defined in the source code.
- Suggested causes and checks are preliminary and require independent verification.
- Pattern-based masking cannot guarantee that every sensitive value is removed.

These limitations describe the current prototype and should be considered when interpreting its output.

## Potential Future Work

Possible extensions for future versions include:

- Parsing additional sections and formats found in Android bug reports.
- Expanding and validating diagnostic rules against a larger dataset of real-world reports.
- Improving evidence ranking and reducing duplicate or irrelevant log entries.
- Adding structured analysis for reboot, crash, ANR, and hardware-related events.
- Introducing automated tests and documented evaluation metrics.
- Providing exportable diagnostic summaries and report history.
- Adding optional AI-service integration with explicit user consent and privacy controls.

## Project Structure

```text
android-bugreport-assistant/
├── BugReport_Assistant.py   # Main application
├── README.md                # Project documentation
├── LICENSE                  # Project license
└── .gitignore               # Git ignore rules
```

The `reports/` directory is created automatically when the application runs.

## Contributing

Suggestions, bug reports, and improvements are welcome.

When reporting an issue, include the operating system, Python version, Android version (when relevant), steps to reproduce the problem, and a sanitized log excerpt where possible.

**Do not publish unredacted bug reports.** They may contain personal information or device-identifying data.

## License

This project is distributed under the terms of the GNU General public license v3

## Disclaimer

This software is an academic research and technical-assistance prototype. It is intended to support diagnostic investigation and does not replace professional device diagnostics, manufacturer service procedures, or verified hardware testing.
