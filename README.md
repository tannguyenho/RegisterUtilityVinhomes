# Vinhomes Utility Booking Automation

An automated utility booking system for Vinhomes residents. This Python application automatically books utilities (gyms, pools, sports facilities, etc.) at your preferred time by integrating with the Vinhomes Resident API.

## Features

- **Automatic Authentication**: Handles login and token refresh automatically
- **Scheduled Booking**: Books utilities at a specific date and time
- **Smart Session Management**: Maintains session state and auto-refreshes tokens every 20 hours
- **Comprehensive Logging**: Detailed logs for monitoring and debugging
- **Countdown Timer**: Shows countdown to booking attempt
- **Configurable**: Easy configuration through environment variables

## Requirements

- Python 3.7 or higher
- Internet connection
- Valid Vinhomes resident account credentials

## Installation

1. Clone or download this repository:

```bash
git clone <repository-url>
cd RegisterUtilityVinhomes
```

2. Install required dependencies:

```bash
pip install requests python-dotenv
```

## Configuration

Create or edit the `.env` file in the project root directory with the following parameters:

```env
# Vinhomes account credentials
username=your_username
password=your_password

# Device information (get from your mobile device)
device-inf=21081111RG Xiaomi 36
device-id=37ae064a690b504b

# Booking configuration
countdown=60                      # Seconds before booking time to start checking
date=18/01/2026 00:00:00         # Target booking date (DD/MM/YYYY HH:MM:SS)
timeStart=08:48:00                # Time to start booking (HH:MM:SS)
```

### Configuration Parameters

| Parameter    | Description                                       | Example                |
| ------------ | ------------------------------------------------- | ---------------------- |
| `username`   | Your Vinhomes account username/email              | `user@example.com`     |
| `password`   | Your Vinhomes account password                    | `yourpassword123`      |
| `device-inf` | Device information string                         | `21081111RG Xiaomi 36` |
| `device-id`  | Unique device identifier                          | `37ae064a690b504b`     |
| `countdown`  | Seconds before target time to start checking      | `60`                   |
| `date`       | Target booking date in DD/MM/YYYY HH:MM:SS format | `18/01/2026 00:00:00`  |
| `timeStart`  | Time to execute booking in HH:MM:SS format        | `08:48:00`             |

## Usage

### Basic Usage

Run the application:

```bash
python app.py
```

The application will:

1. Load configuration from `.env` file
2. Authenticate with Vinhomes API
3. Wait until the specified `timeStart`
4. Start countdown when within `countdown` seconds
5. Attempt to book the utility at the exact time
6. Continue running and attempting bookings every hour

### Session Management

The application automatically manages authentication:

- Stores session data in `session.json`
- Refreshes tokens every 20 hours
- Re-authenticates automatically if needed

### Logs

All application activity is logged to:

- **Console**: Real-time output
- **app.log**: Persistent log file for troubleshooting

## How It Works

### Booking Workflow

The application follows a strict 5-step workflow to successfully book a utility. Each step must be executed in the correct order:

#### 1. Authentication & Scheduling

- **Authentication**: Logs in using credentials from `.env`
- **Wait for Schedule**: Waits until the configured date and time
- **Countdown**: Starts countdown when within specified seconds

#### 2. Utility Booking Process

The booking process follows these exact steps in sequence:

**Step 1: `getUtilityBookingTime(utilityId, bookingDate)`**

- Retrieves available booking time slots for the specified utility
- Parameters:
  - `utilityId`: ID of the utility to book (e.g., "1739" for gym)
  - `bookingDate`: Target booking date in DD/MM/YYYY HH:MM:SS format
- Returns: List of available time constraints with IDs and time ranges

**Step 2: `selectUtilityClassifies(utilityId, timeConstraintId, monthlyTicket, fromTime)`**

- Gets available classifications/categories for the utility
- Parameters:
  - `utilityId`: ID of the utility
  - `timeConstraintId`: Time slot ID from Step 1
  - `monthlyTicket`: Boolean (True for monthly pass, False for single booking)
  - `fromTime`: Start time in milliseconds
- Returns: Available utility classifications (e.g., different types of courts or areas)

**Step 3: `selectUtilityPlace(utilityId, classifyId, fromTime, timeConstraintId, monthlyTicket)`**

- Selects an available place/location for the utility
- Parameters:
  - `utilityId`: ID of the utility
  - `classifyId`: Classification ID from Step 2
  - `fromTime`: Start time in milliseconds
  - `timeConstraintId`: Time slot ID from Step 1
  - `monthlyTicket`: Boolean for ticket type
- Returns: Available places with their IDs and availability status

**Step 4: `viewTicketInfo(bookingDate, placeUtilityId, timeConstraintId)`**

- Views and validates ticket information before booking
- Parameters:
  - `bookingDate`: Target booking date
  - `placeUtilityId`: Place ID from Step 3
  - `timeConstraintId`: Time slot ID from Step 1
- Returns: Ticket details including price, availability, and booking rules

**Step 5: `doBooking(bookingDate, placeId, timeConstraintId, utilityId)`**

- Executes the final booking
- Parameters:
  - `bookingDate`: Target booking date
  - `placeId`: Place ID from Step 3
  - `timeConstraintId`: Time slot ID from Step 1
  - `utilityId`: ID of the utility
- Returns: Booking confirmation with booking ID

#### 3. Continuous Operation

- Repeats the entire booking workflow every hour
- Automatically refreshes authentication tokens as needed

### API Integration

This application uses the unofficial Vinhomes Resident API. For complete API documentation, see:

**[Vinhomes Resident API Documentation](https://documenter.getpostman.com/view/22928217/2sBXc7Ljt5)**

#### Key Endpoints Used

- `POST /iam/v0/security/oauth-login` - User authentication
- `POST /iam/v0/security/refresh-token` - Token refresh
- `GET /utility/v0/utility/{utilityId}/booking-time` - Get available time slots
- `GET /utility/v0/utility/{utilityId}/classifies` - Get utility classifications
- `GET /utility/v0/utility/{utilityId}/places` - Get available places
- `GET /utility/v0/utility/ticket-info` - Get ticket information
- `POST /utility/v0/customer-utility/booking` - Create booking

## Customization

### Modifying Booking Parameters

Edit the `workflow()` function in `app.py` to customize:

```python
def workflow():
    # Change utility ID
    utilityId = "1739"  # Your desired utility ID

    # Change booking date
    bookingDate = os.getenv("date", "28/01/2026 00:00:00")

    # Modify other parameters as needed
```

### Adding Multiple Utilities

You can modify the workflow to book multiple utilities by calling `workflow()` with different parameters in a loop.

## Troubleshooting

### Common Issues

1. **Authentication Failed**
   - Verify username and password in `.env`
   - Check if your account is active
   - Ensure device info is correct

2. **Booking Failed**
   - Check if the utility is available
   - Verify the booking date is valid
   - Ensure you don't have conflicting bookings

3. **Token Expired**
   - Delete `session.json` and restart the application
   - Check system time is correct

### Debug Mode

Check `app.log` for detailed error messages:

```bash
tail -f app.log
```

## Technical Details

### Checksum Function (`cs`)

The application implements a security checksum function to validate API requests. This function generates a SHA-256 hash used for request authentication.

#### How It Works

The `cs()` function implements the following algorithm:

1. **Sum Calculation**: Takes an optional array of numeric values and sums them

   ```python
   result = sum(items)  # Sum of all items in the array
   ```

2. **Secret Concatenation**: Appends a secret suffix to the sum

   ```python
   secret_suffix = "tqVtg9GqwUiKbHqkSG4BpMyXPu3BbpUHmzOqgEQa1KYJZ1Ckv8@@@"
   final_string = str(result) + secret_suffix
   ```

   > **Note**: The `secret_suffix` value was obtained through reverse engineering the Vinhomes Resident mobile application using [blutter](https://github.com/worawit/blutter), a Flutter reverse engineering framework.

3. **SHA-256 Hashing**: Generates a SHA-256 hash of the final string
   ```python
   encoded_bytes = final_string.encode("utf-8")
   sha256_hash = hashlib.sha256(encoded_bytes)
   return sha256_hash.hexdigest()
   ```

#### Function Signature

```python
def cs(items=None):
    """
    Generate checksum hash for API request validation.

    Args:
        items (list, optional): Array of numeric values to sum. Defaults to None.

    Returns:
        str: SHA-256 hexadecimal hash string

    Example:
        >>> cs([1, 2, 3])
        'a1b2c3...'  # SHA-256 hash of "6tqVtg9GqwUiKbHqkSG4BpMyXPu3BbpUHmzOqgEQa1KYJZ1Ckv8@@@"
    """
```

#### Purpose

The checksum is used to:

- Verify request integrity
- Prevent tampering with API requests
- Provide an additional layer of security for sensitive operations

The Vinhomes API expects this checksum in certain requests to validate that the request originates from an authorized client.

## API Reference

For comprehensive API documentation including request/response formats, authentication flow, and all available endpoints, visit:

**[https://documenter.getpostman.com/view/22928217/2sBXc7Ljt5](https://documenter.getpostman.com/view/22928217/2sBXc7Ljt5)**

## Important Notes

- This is an **unofficial** tool and is not affiliated with Vinhomes
- Use responsibly and in accordance with Vinhomes terms of service
- Booking success depends on utility availability
- The application must be running continuously for scheduled bookings
- Internet connection is required at all times

## Disclaimer

This project is for educational purposes only. The author is not responsible for any misuse or violations of Vinhomes' terms of service. Use at your own risk.

## License

MIT License - See LICENSE file for details

## Support

For issues or questions:

1. Check the logs in `app.log`
2. Review the [API Documentation](https://documenter.getpostman.com/view/22928217/2sBXc7Ljt5)
3. Open an issue on the repository

---

**Last Updated**: February 2026
