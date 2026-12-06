"""Register map constants of the SAdiy PL sweep engine.

generated from regmap.toml by gen_regs.py, do not edit.
"""

ADDR_WIDTH = 12
MAP_VERSION = 0x00020006
ID_MAGIC = 0x53410001


def get_field(word, lsb, width):
    """Extract the field at bit lsb, width bits wide, from a 32-bit word."""
    return (word >> lsb) & ((1 << width) - 1)


def set_field(word, lsb, width, value):
    """Return word with the field at lsb / width replaced by value (value is masked)."""
    mask = ((1 << width) - 1) << lsb
    return (word & ~mask) | ((value << lsb) & mask)


# register offsets, field positions and reset values

ID = 0x000
ID_RESET = 0x53410001
ID_MAGIC_LSB = 0
ID_MAGIC_WIDTH = 32
ID_MAGIC_MASK = 0xFFFFFFFF

VERSION = 0x004
VERSION_RESET = 0x00020006
VERSION_VERSION_LSB = 0
VERSION_VERSION_WIDTH = 32
VERSION_VERSION_MASK = 0xFFFFFFFF

CTRL = 0x008
CTRL_RESET = 0x00000000
CTRL_START_LSB = 0
CTRL_START_WIDTH = 1
CTRL_START_MASK = 0x00000001
CTRL_ABORT_LSB = 1
CTRL_ABORT_WIDTH = 1
CTRL_ABORT_MASK = 0x00000002
CTRL_SOFT_RESET_LSB = 2
CTRL_SOFT_RESET_WIDTH = 1
CTRL_SOFT_RESET_MASK = 0x00000004
CTRL_IRQ_EN_LSB = 3
CTRL_IRQ_EN_WIDTH = 1
CTRL_IRQ_EN_MASK = 0x00000008
CTRL_PIN_OWNER_LSB = 4
CTRL_PIN_OWNER_WIDTH = 1
CTRL_PIN_OWNER_MASK = 0x00000010
CTRL_STOP_ON_ERR_LSB = 5
CTRL_STOP_ON_ERR_WIDTH = 1
CTRL_STOP_ON_ERR_MASK = 0x00000020
CTRL_IRQ_ACK_LSB = 6
CTRL_IRQ_ACK_WIDTH = 1
CTRL_IRQ_ACK_MASK = 0x00000040

STATUS = 0x00C
STATUS_RESET = 0x00000000
STATUS_BUSY_LSB = 0
STATUS_BUSY_WIDTH = 1
STATUS_BUSY_MASK = 0x00000001
STATUS_DONE_LSB = 1
STATUS_DONE_WIDTH = 1
STATUS_DONE_MASK = 0x00000002
STATUS_ERR_LOCK_LSB = 2
STATUS_ERR_LOCK_WIDTH = 1
STATUS_ERR_LOCK_MASK = 0x00000004
STATUS_ABORTED_LSB = 3
STATUS_ABORTED_WIDTH = 1
STATUS_ABORTED_MASK = 0x00000008
STATUS_LD_NOW_LSB = 4
STATUS_LD_NOW_WIDTH = 1
STATUS_LD_NOW_MASK = 0x00000010
STATUS_WAIT_SAMPLE_LSB = 5
STATUS_WAIT_SAMPLE_WIDTH = 1
STATUS_WAIT_SAMPLE_MASK = 0x00000020
STATUS_ERR_TABLE_LSB = 6
STATUS_ERR_TABLE_WIDTH = 1
STATUS_ERR_TABLE_MASK = 0x00000040
STATUS_PIN_OWNER_ACT_LSB = 7
STATUS_PIN_OWNER_ACT_WIDTH = 1
STATUS_PIN_OWNER_ACT_MASK = 0x00000080
STATUS_STATE_LSB = 8
STATUS_STATE_WIDTH = 4
STATUS_STATE_MASK = 0x00000F00

N_ENTRIES = 0x010
N_ENTRIES_RESET = 0x00000000
N_ENTRIES_N_LSB = 0
N_ENTRIES_N_WIDTH = 16
N_ENTRIES_N_MASK = 0x0000FFFF

N_AVG = 0x014
N_AVG_RESET = 0x00000001
N_AVG_N_LSB = 0
N_AVG_N_WIDTH = 12
N_AVG_N_MASK = 0x00000FFF

SPI_DIV = 0x018
SPI_DIV_RESET = 0x00000005
SPI_DIV_DIV_LSB = 0
SPI_DIV_DIV_WIDTH = 8
SPI_DIV_DIV_MASK = 0x000000FF

T_ATT_GAP_CYC = 0x01C
T_ATT_GAP_CYC_RESET = 0x00000064
T_ATT_GAP_CYC_CYCLES_LSB = 0
T_ATT_GAP_CYC_CYCLES_WIDTH = 16
T_ATT_GAP_CYC_CYCLES_MASK = 0x0000FFFF

T_MIN_US = 0x020
T_MIN_US_RESET = 0x000000C8
T_MIN_US_US_LSB = 0
T_MIN_US_US_WIDTH = 20
T_MIN_US_US_MASK = 0x000FFFFF

T_LOCK_STABLE_US = 0x024
T_LOCK_STABLE_US_RESET = 0x00000032
T_LOCK_STABLE_US_US_LSB = 0
T_LOCK_STABLE_US_US_WIDTH = 20
T_LOCK_STABLE_US_US_MASK = 0x000FFFFF

T_LOCK_TIMEOUT_US = 0x028
T_LOCK_TIMEOUT_US_RESET = 0x00002710
T_LOCK_TIMEOUT_US_US_LSB = 0
T_LOCK_TIMEOUT_US_US_WIDTH = 20
T_LOCK_TIMEOUT_US_US_MASK = 0x000FFFFF

T_SETTLE_US = 0x02C
T_SETTLE_US_RESET = 0x000001F4
T_SETTLE_US_US_LSB = 0
T_SETTLE_US_US_WIDTH = 20
T_SETTLE_US_US_MASK = 0x000FFFFF

PE4302 = 0x030
PE4302_RESET = 0x0000013F
PE4302_MANUAL_LSB = 0
PE4302_MANUAL_WIDTH = 6
PE4302_MANUAL_MASK = 0x0000003F
PE4302_ACTIVE_HIGH_LSB = 8
PE4302_ACTIVE_HIGH_WIDTH = 1
PE4302_ACTIVE_HIGH_MASK = 0x00000100

PIN_STATE = 0x034
PIN_STATE_RESET = 0x00000000
PIN_STATE_LD_LSB = 8
PIN_STATE_LD_WIDTH = 1
PIN_STATE_LD_MASK = 0x00000100
PIN_STATE_LE_LSB = 9
PIN_STATE_LE_WIDTH = 1
PIN_STATE_LE_MASK = 0x00000200
PIN_STATE_CLK_LSB = 10
PIN_STATE_CLK_WIDTH = 1
PIN_STATE_CLK_MASK = 0x00000400
PIN_STATE_DAT_LSB = 11
PIN_STATE_DAT_WIDTH = 1
PIN_STATE_DAT_MASK = 0x00000800
PIN_STATE_CE_LSB = 12
PIN_STATE_CE_WIDTH = 1
PIN_STATE_CE_MASK = 0x00001000
PIN_STATE_SCL_LSB = 13
PIN_STATE_SCL_WIDTH = 1
PIN_STATE_SCL_MASK = 0x00002000
PIN_STATE_SDA_LSB = 14
PIN_STATE_SDA_WIDTH = 1
PIN_STATE_SDA_MASK = 0x00004000
PIN_STATE_I2C_PL_LSB = 15
PIN_STATE_I2C_PL_WIDTH = 1
PIN_STATE_I2C_PL_MASK = 0x00008000

DET_CFG = 0x038
DET_CFG_RESET = 0x00000000
DET_CFG_SRC_LSB = 0
DET_CFG_SRC_WIDTH = 2
DET_CFG_SRC_MASK = 0x00000003
DET_CFG_MODE_LSB = 4
DET_CFG_MODE_WIDTH = 1
DET_CFG_MODE_MASK = 0x00000010
DET_CFG_STREAM_LSB = 8
DET_CFG_STREAM_WIDTH = 1
DET_CFG_STREAM_MASK = 0x00000100

DET_TEST = 0x03C
DET_TEST_RESET = 0x00000000
DET_TEST_BASE_LSB = 0
DET_TEST_BASE_WIDTH = 16
DET_TEST_BASE_MASK = 0x0000FFFF

DET_PUSH = 0x040
DET_PUSH_RESET = 0x00000000
DET_PUSH_SAMPLE_LSB = 0
DET_PUSH_SAMPLE_WIDTH = 16
DET_PUSH_SAMPLE_MASK = 0x0000FFFF

FIRST_ERR_INDEX = 0x044
FIRST_ERR_INDEX_RESET = 0x00000000
FIRST_ERR_INDEX_INDEX_LSB = 0
FIRST_ERR_INDEX_INDEX_WIDTH = 16
FIRST_ERR_INDEX_INDEX_MASK = 0x0000FFFF

POINT_COUNT = 0x048
POINT_COUNT_RESET = 0x00000000
POINT_COUNT_COUNT_LSB = 0
POINT_COUNT_COUNT_WIDTH = 16
POINT_COUNT_COUNT_MASK = 0x0000FFFF

SWEEP_COUNT = 0x04C
SWEEP_COUNT_RESET = 0x00000000
SWEEP_COUNT_COUNT_LSB = 0
SWEEP_COUNT_COUNT_WIDTH = 32
SWEEP_COUNT_COUNT_MASK = 0xFFFFFFFF

ENTRY_INDEX = 0x050
ENTRY_INDEX_RESET = 0x00000000
ENTRY_INDEX_INDEX_LSB = 0
ENTRY_INDEX_INDEX_WIDTH = 16
ENTRY_INDEX_INDEX_MASK = 0x0000FFFF

TABLE_ADDR = 0x060
TABLE_ADDR_RESET = 0x00000000
TABLE_ADDR_INDEX_LSB = 0
TABLE_ADDR_INDEX_WIDTH = 16
TABLE_ADDR_INDEX_MASK = 0x0000FFFF

TABLE_W0 = 0x064
TABLE_W0_RESET = 0x00000000
TABLE_W0_WORD_LSB = 0
TABLE_W0_WORD_WIDTH = 32
TABLE_W0_WORD_MASK = 0xFFFFFFFF

TABLE_W1 = 0x068
TABLE_W1_RESET = 0x00000000
TABLE_W1_ATT_LSB = 0
TABLE_W1_ATT_WIDTH = 6
TABLE_W1_ATT_MASK = 0x0000003F
TABLE_W1_NCO_RESTART_LSB = 6
TABLE_W1_NCO_RESTART_WIDTH = 1
TABLE_W1_NCO_RESTART_MASK = 0x00000040
TABLE_W1_NO_WAIT_LSB = 7
TABLE_W1_NO_WAIT_WIDTH = 1
TABLE_W1_NO_WAIT_MASK = 0x00000080
TABLE_W1_SPI_EN_LSB = 8
TABLE_W1_SPI_EN_WIDTH = 1
TABLE_W1_SPI_EN_MASK = 0x00000100
TABLE_W1_ATT_EN_LSB = 9
TABLE_W1_ATT_EN_WIDTH = 1
TABLE_W1_ATT_EN_MASK = 0x00000200
TABLE_W1_MEASURE_LSB = 10
TABLE_W1_MEASURE_WIDTH = 1
TABLE_W1_MEASURE_MASK = 0x00000400
TABLE_W1_SKIP_LOCK_LSB = 11
TABLE_W1_SKIP_LOCK_WIDTH = 1
TABLE_W1_SKIP_LOCK_MASK = 0x00000800

RESULT_ADDR = 0x070
RESULT_ADDR_RESET = 0x00000000
RESULT_ADDR_INDEX_LSB = 0
RESULT_ADDR_INDEX_WIDTH = 16
RESULT_ADDR_INDEX_MASK = 0x0000FFFF

RESULT_DATA = 0x074
RESULT_DATA_RESET = 0x00000000
RESULT_DATA_SUM_LSB = 0
RESULT_DATA_SUM_WIDTH = 28
RESULT_DATA_SUM_MASK = 0x0FFFFFFF
RESULT_DATA_UNLOCKED_LSB = 31
RESULT_DATA_UNLOCKED_WIDTH = 1
RESULT_DATA_UNLOCKED_MASK = 0x80000000

CAPS = 0x078
CAPS_RESET = 0x00000000
CAPS_TABLE_AW_LSB = 0
CAPS_TABLE_AW_WIDTH = 8
CAPS_TABLE_AW_MASK = 0x000000FF
CAPS_RESULT_AW_LSB = 8
CAPS_RESULT_AW_WIDTH = 8
CAPS_RESULT_AW_MASK = 0x0000FF00
CAPS_CLK_MHZ_LSB = 16
CAPS_CLK_MHZ_WIDTH = 16
CAPS_CLK_MHZ_MASK = 0xFFFF0000

FEATURES = 0x07C
FEATURES_RESET = 0x00000000
FEATURES_POINT_GROUP_LSB = 0
FEATURES_POINT_GROUP_WIDTH = 1
FEATURES_POINT_GROUP_MASK = 0x00000001
FEATURES_CHANNELS_LSB = 2
FEATURES_CHANNELS_WIDTH = 1
FEATURES_CHANNELS_MASK = 0x00000004
FEATURES_FFT_LSB = 3
FEATURES_FFT_WIDTH = 1
FEATURES_FFT_MASK = 0x00000008
FEATURES_CAPTURE_LSB = 4
FEATURES_CAPTURE_WIDTH = 1
FEATURES_CAPTURE_MASK = 0x00000010

ATT_I2C = 0x080
ATT_I2C_RESET = 0x00000327
ATT_I2C_ADDR_LSB = 0
ATT_I2C_ADDR_WIDTH = 7
ATT_I2C_ADDR_MASK = 0x0000007F
ATT_I2C_P3_LSB = 8
ATT_I2C_P3_WIDTH = 1
ATT_I2C_P3_MASK = 0x00000100
ATT_I2C_P7_LSB = 9
ATT_I2C_P7_WIDTH = 1
ATT_I2C_P7_MASK = 0x00000200

ATT_I2C_DIV = 0x084
ATT_I2C_DIV_RESET = 0x000000FA
ATT_I2C_DIV_DIV_LSB = 0
ATT_I2C_DIV_DIV_WIDTH = 12
ATT_I2C_DIV_DIV_MASK = 0x00000FFF

ATT_STAT = 0x088
ATT_STAT_RESET = 0x00000000
ATT_STAT_LEVELS_LSB = 0
ATT_STAT_LEVELS_WIDTH = 6
ATT_STAT_LEVELS_MASK = 0x0000003F
ATT_STAT_BYTE_LSB = 8
ATT_STAT_BYTE_WIDTH = 8
ATT_STAT_BYTE_MASK = 0x0000FF00
ATT_STAT_ERR_NACK_LSB = 16
ATT_STAT_ERR_NACK_WIDTH = 1
ATT_STAT_ERR_NACK_MASK = 0x00010000
ATT_STAT_BUSY_LSB = 17
ATT_STAT_BUSY_WIDTH = 1
ATT_STAT_BUSY_MASK = 0x00020000
ATT_STAT_COUNT_LSB = 24
ATT_STAT_COUNT_WIDTH = 8
ATT_STAT_COUNT_MASK = 0xFF000000

ADF_PINS = 0x090
ADF_PINS_RESET = 0x00000001
ADF_PINS_CE_LSB = 0
ADF_PINS_CE_WIDTH = 1
ADF_PINS_CE_MASK = 0x00000001

GEN_CFG = 0x0A0
GEN_CFG_RESET = 0x400003E8
GEN_CFG_DIV_LSB = 0
GEN_CFG_DIV_WIDTH = 16
GEN_CFG_DIV_MASK = 0x0000FFFF
GEN_CFG_LEN_M1_LSB = 16
GEN_CFG_LEN_M1_WIDTH = 12
GEN_CFG_LEN_M1_MASK = 0x0FFF0000
GEN_CFG_SYNC_LSB = 30
GEN_CFG_SYNC_WIDTH = 1
GEN_CFG_SYNC_MASK = 0x40000000
GEN_CFG_ENABLE_LSB = 31
GEN_CFG_ENABLE_WIDTH = 1
GEN_CFG_ENABLE_MASK = 0x80000000

GEN_ADDR = 0x0A4
GEN_ADDR_RESET = 0x00000000
GEN_ADDR_INDEX_LSB = 0
GEN_ADDR_INDEX_WIDTH = 12
GEN_ADDR_INDEX_MASK = 0x00000FFF

GEN_DATA = 0x0A8
GEN_DATA_RESET = 0x00000000
GEN_DATA_SAMPLE_LSB = 0
GEN_DATA_SAMPLE_WIDTH = 16
GEN_DATA_SAMPLE_MASK = 0x0000FFFF

IF_NCO = 0x0B0
IF_NCO_RESET = 0x00000000
IF_NCO_INC_LSB = 0
IF_NCO_INC_WIDTH = 32
IF_NCO_INC_MASK = 0xFFFFFFFF

IF_NCO_STEP = 0x0B4
IF_NCO_STEP_RESET = 0x00000000
IF_NCO_STEP_STEP_LSB = 0
IF_NCO_STEP_STEP_WIDTH = 32
IF_NCO_STEP_STEP_MASK = 0xFFFFFFFF

IF_CIC = 0x0B8
IF_CIC_RESET = 0x040B0010
IF_CIC_R_LSB = 0
IF_CIC_R_WIDTH = 16
IF_CIC_R_MASK = 0x0000FFFF
IF_CIC_SHIFT_LSB = 16
IF_CIC_SHIFT_WIDTH = 6
IF_CIC_SHIFT_MASK = 0x003F0000
IF_CIC_SKIP_LSB = 24
IF_CIC_SKIP_WIDTH = 4
IF_CIC_SKIP_MASK = 0x0F000000

FE_CFG = 0x0C0
FE_CFG_RESET = 0x00010200
FE_CFG_ENABLE_LSB = 0
FE_CFG_ENABLE_WIDTH = 1
FE_CFG_ENABLE_MASK = 0x00000001
FE_CFG_SRC_LSB = 1
FE_CFG_SRC_WIDTH = 2
FE_CFG_SRC_MASK = 0x00000006
FE_CFG_TWOS_LSB = 3
FE_CFG_TWOS_WIDTH = 1
FE_CFG_TWOS_MASK = 0x00000008
FE_CFG_TG_MODE_LSB = 4
FE_CFG_TG_MODE_WIDTH = 2
FE_CFG_TG_MODE_MASK = 0x00000030
FE_CFG_CLEAR_LSB = 6
FE_CFG_CLEAR_WIDTH = 1
FE_CFG_CLEAR_MASK = 0x00000040
FE_CFG_DIV_LSB = 8
FE_CFG_DIV_WIDTH = 8
FE_CFG_DIV_MASK = 0x0000FF00
FE_CFG_PHASE_LSB = 16
FE_CFG_PHASE_WIDTH = 8
FE_CFG_PHASE_MASK = 0x00FF0000

FE_TIE = 0x0C4
FE_TIE_RESET = 0x00000800
FE_TIE_CODE_LSB = 0
FE_TIE_CODE_WIDTH = 12
FE_TIE_CODE_MASK = 0x00000FFF
FE_TIE_OTR_LSB = 16
FE_TIE_OTR_WIDTH = 1
FE_TIE_OTR_MASK = 0x00010000

FE_TG_INC = 0x0C8
FE_TG_INC_RESET = 0x36C8B439
FE_TG_INC_INC_LSB = 0
FE_TG_INC_INC_WIDTH = 32
FE_TG_INC_INC_MASK = 0xFFFFFFFF

FE_STAT = 0x0CC
FE_STAT_RESET = 0x00000000
FE_STAT_LAST_CODE_LSB = 0
FE_STAT_LAST_CODE_WIDTH = 12
FE_STAT_LAST_CODE_MASK = 0x00000FFF
FE_STAT_LAST_OTR_LSB = 12
FE_STAT_LAST_OTR_WIDTH = 1
FE_STAT_LAST_OTR_MASK = 0x00001000
FE_STAT_OTR_SEEN_LSB = 13
FE_STAT_OTR_SEEN_WIDTH = 1
FE_STAT_OTR_SEEN_MASK = 0x00002000
FE_STAT_COUNT_LSB = 16
FE_STAT_COUNT_WIDTH = 16
FE_STAT_COUNT_MASK = 0xFFFF0000

CAP_CTRL = 0x0D0
CAP_CTRL_RESET = 0x00000000
CAP_CTRL_ARM_LSB = 0
CAP_CTRL_ARM_WIDTH = 1
CAP_CTRL_ARM_MASK = 0x00000001
CAP_CTRL_CLEAR_LSB = 1
CAP_CTRL_CLEAR_WIDTH = 1
CAP_CTRL_CLEAR_MASK = 0x00000002
CAP_CTRL_LEN_LSB = 16
CAP_CTRL_LEN_WIDTH = 15
CAP_CTRL_LEN_MASK = 0x7FFF0000

CAP_STAT = 0x0D4
CAP_STAT_RESET = 0x00000000
CAP_STAT_BUSY_LSB = 0
CAP_STAT_BUSY_WIDTH = 1
CAP_STAT_BUSY_MASK = 0x00000001
CAP_STAT_DONE_LSB = 1
CAP_STAT_DONE_WIDTH = 1
CAP_STAT_DONE_MASK = 0x00000002
CAP_STAT_OVR_SEEN_LSB = 2
CAP_STAT_OVR_SEEN_WIDTH = 1
CAP_STAT_OVR_SEEN_MASK = 0x00000004
CAP_STAT_DEPTH_AW_LSB = 8
CAP_STAT_DEPTH_AW_WIDTH = 4
CAP_STAT_DEPTH_AW_MASK = 0x00000F00
CAP_STAT_COUNT_LSB = 16
CAP_STAT_COUNT_WIDTH = 15
CAP_STAT_COUNT_MASK = 0x7FFF0000

CAP_ADDR = 0x0D8
CAP_ADDR_RESET = 0x00000000
CAP_ADDR_INDEX_LSB = 0
CAP_ADDR_INDEX_WIDTH = 16
CAP_ADDR_INDEX_MASK = 0x0000FFFF

CAP_DATA = 0x0DC
CAP_DATA_RESET = 0x00000000
CAP_DATA_SAMPLE_LSB = 0
CAP_DATA_SAMPLE_WIDTH = 12
CAP_DATA_SAMPLE_MASK = 0x00000FFF
CAP_DATA_OVR_LSB = 12
CAP_DATA_OVR_WIDTH = 1
CAP_DATA_OVR_MASK = 0x00001000

DDC = 0x0E0
DDC_RESET = 0x00000001
DDC_N_CH_LSB = 0
DDC_N_CH_WIDTH = 4
DDC_N_CH_MASK = 0x0000000F
DDC_K_LSB = 8
DDC_K_WIDTH = 4
DDC_K_MASK = 0x00000F00

DDC_CH_STEP = 0x0E4
DDC_CH_STEP_RESET = 0x00000000
DDC_CH_STEP_STEP_LSB = 0
DDC_CH_STEP_STEP_WIDTH = 32
DDC_CH_STEP_STEP_MASK = 0xFFFFFFFF

FFT = 0x0E8
FFT_RESET = 0x00000080
FFT_ENABLE_LSB = 0
FFT_ENABLE_WIDTH = 1
FFT_ENABLE_MASK = 0x00000001
FFT_HANN_LSB = 1
FFT_HANN_WIDTH = 1
FFT_HANN_MASK = 0x00000002
FFT_LOGN_LSB = 4
FFT_LOGN_WIDTH = 4
FFT_LOGN_MASK = 0x000000F0
FFT_LOGN_MAX_LSB = 8
FFT_LOGN_MAX_WIDTH = 4
FFT_LOGN_MAX_MASK = 0x00000F00

FFT_BINS = 0x0EC
FFT_BINS_RESET = 0x00000000
FFT_BINS_FIRST_LSB = 0
FFT_BINS_FIRST_WIDTH = 12
FFT_BINS_FIRST_MASK = 0x00000FFF
FFT_BINS_N_LSB = 16
FFT_BINS_N_WIDTH = 13
FFT_BINS_N_MASK = 0x1FFF0000


REGISTERS = {
    "ID": {
        "offset": 0x000,
        "ext": False,
        "fields": {
            "magic": {"lsb": 0, "width": 32, "access": "const", "reset": 0x53410001},
        },
    },
    "VERSION": {
        "offset": 0x004,
        "ext": False,
        "fields": {
            "version": {"lsb": 0, "width": 32, "access": "const", "reset": 0x00020006},
        },
    },
    "CTRL": {
        "offset": 0x008,
        "ext": False,
        "fields": {
            "start": {"lsb": 0, "width": 1, "access": "w1p", "reset": 0x00000000},
            "abort": {"lsb": 1, "width": 1, "access": "w1p", "reset": 0x00000000},
            "soft_reset": {"lsb": 2, "width": 1, "access": "w1p", "reset": 0x00000000},
            "irq_en": {"lsb": 3, "width": 1, "access": "rw", "reset": 0x00000000},
            "pin_owner": {"lsb": 4, "width": 1, "access": "rw", "reset": 0x00000000},
            "stop_on_err": {"lsb": 5, "width": 1, "access": "rw", "reset": 0x00000000},
            "irq_ack": {"lsb": 6, "width": 1, "access": "w1p", "reset": 0x00000000},
        },
    },
    "STATUS": {
        "offset": 0x00C,
        "ext": False,
        "fields": {
            "busy": {"lsb": 0, "width": 1, "access": "ro", "reset": 0x00000000},
            "done": {"lsb": 1, "width": 1, "access": "ro", "reset": 0x00000000},
            "err_lock": {"lsb": 2, "width": 1, "access": "ro", "reset": 0x00000000},
            "aborted": {"lsb": 3, "width": 1, "access": "ro", "reset": 0x00000000},
            "ld_now": {"lsb": 4, "width": 1, "access": "ro", "reset": 0x00000000},
            "wait_sample": {"lsb": 5, "width": 1, "access": "ro", "reset": 0x00000000},
            "err_table": {"lsb": 6, "width": 1, "access": "ro", "reset": 0x00000000},
            "pin_owner_act": {"lsb": 7, "width": 1, "access": "ro", "reset": 0x00000000},
            "state": {"lsb": 8, "width": 4, "access": "ro", "reset": 0x00000000},
        },
    },
    "N_ENTRIES": {
        "offset": 0x010,
        "ext": False,
        "fields": {
            "n": {"lsb": 0, "width": 16, "access": "rw", "reset": 0x00000000},
        },
    },
    "N_AVG": {
        "offset": 0x014,
        "ext": False,
        "fields": {
            "n": {"lsb": 0, "width": 12, "access": "rw", "reset": 0x00000001},
        },
    },
    "SPI_DIV": {
        "offset": 0x018,
        "ext": False,
        "fields": {
            "div": {"lsb": 0, "width": 8, "access": "rw", "reset": 0x00000005},
        },
    },
    "T_ATT_GAP_CYC": {
        "offset": 0x01C,
        "ext": False,
        "fields": {
            "cycles": {"lsb": 0, "width": 16, "access": "rw", "reset": 0x00000064},
        },
    },
    "T_MIN_US": {
        "offset": 0x020,
        "ext": False,
        "fields": {
            "us": {"lsb": 0, "width": 20, "access": "rw", "reset": 0x000000C8},
        },
    },
    "T_LOCK_STABLE_US": {
        "offset": 0x024,
        "ext": False,
        "fields": {
            "us": {"lsb": 0, "width": 20, "access": "rw", "reset": 0x00000032},
        },
    },
    "T_LOCK_TIMEOUT_US": {
        "offset": 0x028,
        "ext": False,
        "fields": {
            "us": {"lsb": 0, "width": 20, "access": "rw", "reset": 0x00002710},
        },
    },
    "T_SETTLE_US": {
        "offset": 0x02C,
        "ext": False,
        "fields": {
            "us": {"lsb": 0, "width": 20, "access": "rw", "reset": 0x000001F4},
        },
    },
    "PE4302": {
        "offset": 0x030,
        "ext": False,
        "fields": {
            "manual": {"lsb": 0, "width": 6, "access": "rw", "reset": 0x0000003F},
            "active_high": {"lsb": 8, "width": 1, "access": "rw", "reset": 0x00000001},
        },
    },
    "PIN_STATE": {
        "offset": 0x034,
        "ext": False,
        "fields": {
            "ld": {"lsb": 8, "width": 1, "access": "ro", "reset": 0x00000000},
            "le": {"lsb": 9, "width": 1, "access": "ro", "reset": 0x00000000},
            "clk": {"lsb": 10, "width": 1, "access": "ro", "reset": 0x00000000},
            "dat": {"lsb": 11, "width": 1, "access": "ro", "reset": 0x00000000},
            "ce": {"lsb": 12, "width": 1, "access": "ro", "reset": 0x00000000},
            "scl": {"lsb": 13, "width": 1, "access": "ro", "reset": 0x00000000},
            "sda": {"lsb": 14, "width": 1, "access": "ro", "reset": 0x00000000},
            "i2c_pl": {"lsb": 15, "width": 1, "access": "ro", "reset": 0x00000000},
        },
    },
    "DET_CFG": {
        "offset": 0x038,
        "ext": False,
        "fields": {
            "src": {"lsb": 0, "width": 2, "access": "rw", "reset": 0x00000000},
            "mode": {"lsb": 4, "width": 1, "access": "rw", "reset": 0x00000000},
            "stream": {"lsb": 8, "width": 1, "access": "rw", "reset": 0x00000000},
        },
    },
    "DET_TEST": {
        "offset": 0x03C,
        "ext": False,
        "fields": {
            "base": {"lsb": 0, "width": 16, "access": "rw", "reset": 0x00000000},
        },
    },
    "DET_PUSH": {
        "offset": 0x040,
        "ext": True,
        "fields": {
            "sample": {"lsb": 0, "width": 16, "access": "rw", "reset": 0x00000000},
        },
    },
    "FIRST_ERR_INDEX": {
        "offset": 0x044,
        "ext": False,
        "fields": {
            "index": {"lsb": 0, "width": 16, "access": "ro", "reset": 0x00000000},
        },
    },
    "POINT_COUNT": {
        "offset": 0x048,
        "ext": False,
        "fields": {
            "count": {"lsb": 0, "width": 16, "access": "ro", "reset": 0x00000000},
        },
    },
    "SWEEP_COUNT": {
        "offset": 0x04C,
        "ext": False,
        "fields": {
            "count": {"lsb": 0, "width": 32, "access": "ro", "reset": 0x00000000},
        },
    },
    "ENTRY_INDEX": {
        "offset": 0x050,
        "ext": False,
        "fields": {
            "index": {"lsb": 0, "width": 16, "access": "ro", "reset": 0x00000000},
        },
    },
    "TABLE_ADDR": {
        "offset": 0x060,
        "ext": True,
        "fields": {
            "index": {"lsb": 0, "width": 16, "access": "rw", "reset": 0x00000000},
        },
    },
    "TABLE_W0": {
        "offset": 0x064,
        "ext": False,
        "fields": {
            "word": {"lsb": 0, "width": 32, "access": "rw", "reset": 0x00000000},
        },
    },
    "TABLE_W1": {
        "offset": 0x068,
        "ext": True,
        "fields": {
            "att": {"lsb": 0, "width": 6, "access": "rw", "reset": 0x00000000},
            "nco_restart": {"lsb": 6, "width": 1, "access": "rw", "reset": 0x00000000},
            "no_wait": {"lsb": 7, "width": 1, "access": "rw", "reset": 0x00000000},
            "spi_en": {"lsb": 8, "width": 1, "access": "rw", "reset": 0x00000000},
            "att_en": {"lsb": 9, "width": 1, "access": "rw", "reset": 0x00000000},
            "measure": {"lsb": 10, "width": 1, "access": "rw", "reset": 0x00000000},
            "skip_lock": {"lsb": 11, "width": 1, "access": "rw", "reset": 0x00000000},
        },
    },
    "RESULT_ADDR": {
        "offset": 0x070,
        "ext": True,
        "fields": {
            "index": {"lsb": 0, "width": 16, "access": "rw", "reset": 0x00000000},
        },
    },
    "RESULT_DATA": {
        "offset": 0x074,
        "ext": True,
        "fields": {
            "sum": {"lsb": 0, "width": 28, "access": "ro", "reset": 0x00000000},
            "unlocked": {"lsb": 31, "width": 1, "access": "ro", "reset": 0x00000000},
        },
    },
    "CAPS": {
        "offset": 0x078,
        "ext": False,
        "fields": {
            "table_aw": {"lsb": 0, "width": 8, "access": "ro", "reset": 0x00000000},
            "result_aw": {"lsb": 8, "width": 8, "access": "ro", "reset": 0x00000000},
            "clk_mhz": {"lsb": 16, "width": 16, "access": "ro", "reset": 0x00000000},
        },
    },
    "FEATURES": {
        "offset": 0x07C,
        "ext": False,
        "fields": {
            "point_group": {"lsb": 0, "width": 1, "access": "ro", "reset": 0x00000000},
            "channels": {"lsb": 2, "width": 1, "access": "ro", "reset": 0x00000000},
            "fft": {"lsb": 3, "width": 1, "access": "ro", "reset": 0x00000000},
            "capture": {"lsb": 4, "width": 1, "access": "ro", "reset": 0x00000000},
        },
    },
    "ATT_I2C": {
        "offset": 0x080,
        "ext": False,
        "fields": {
            "addr": {"lsb": 0, "width": 7, "access": "rw", "reset": 0x00000027},
            "p3": {"lsb": 8, "width": 1, "access": "rw", "reset": 0x00000001},
            "p7": {"lsb": 9, "width": 1, "access": "rw", "reset": 0x00000001},
        },
    },
    "ATT_I2C_DIV": {
        "offset": 0x084,
        "ext": False,
        "fields": {
            "div": {"lsb": 0, "width": 12, "access": "rw", "reset": 0x000000FA},
        },
    },
    "ATT_STAT": {
        "offset": 0x088,
        "ext": False,
        "fields": {
            "levels": {"lsb": 0, "width": 6, "access": "ro", "reset": 0x00000000},
            "byte": {"lsb": 8, "width": 8, "access": "ro", "reset": 0x00000000},
            "err_nack": {"lsb": 16, "width": 1, "access": "ro", "reset": 0x00000000},
            "busy": {"lsb": 17, "width": 1, "access": "ro", "reset": 0x00000000},
            "count": {"lsb": 24, "width": 8, "access": "ro", "reset": 0x00000000},
        },
    },
    "ADF_PINS": {
        "offset": 0x090,
        "ext": False,
        "fields": {
            "ce": {"lsb": 0, "width": 1, "access": "rw", "reset": 0x00000001},
        },
    },
    "GEN_CFG": {
        "offset": 0x0A0,
        "ext": False,
        "fields": {
            "div": {"lsb": 0, "width": 16, "access": "rw", "reset": 0x000003E8},
            "len_m1": {"lsb": 16, "width": 12, "access": "rw", "reset": 0x00000000},
            "sync": {"lsb": 30, "width": 1, "access": "rw", "reset": 0x00000001},
            "enable": {"lsb": 31, "width": 1, "access": "rw", "reset": 0x00000000},
        },
    },
    "GEN_ADDR": {
        "offset": 0x0A4,
        "ext": True,
        "fields": {
            "index": {"lsb": 0, "width": 12, "access": "rw", "reset": 0x00000000},
        },
    },
    "GEN_DATA": {
        "offset": 0x0A8,
        "ext": True,
        "fields": {
            "sample": {"lsb": 0, "width": 16, "access": "rw", "reset": 0x00000000},
        },
    },
    "IF_NCO": {
        "offset": 0x0B0,
        "ext": False,
        "fields": {
            "inc": {"lsb": 0, "width": 32, "access": "rw", "reset": 0x00000000},
        },
    },
    "IF_NCO_STEP": {
        "offset": 0x0B4,
        "ext": False,
        "fields": {
            "step": {"lsb": 0, "width": 32, "access": "rw", "reset": 0x00000000},
        },
    },
    "IF_CIC": {
        "offset": 0x0B8,
        "ext": False,
        "fields": {
            "r": {"lsb": 0, "width": 16, "access": "rw", "reset": 0x00000010},
            "shift": {"lsb": 16, "width": 6, "access": "rw", "reset": 0x0000000B},
            "skip": {"lsb": 24, "width": 4, "access": "rw", "reset": 0x00000004},
        },
    },
    "FE_CFG": {
        "offset": 0x0C0,
        "ext": False,
        "fields": {
            "enable": {"lsb": 0, "width": 1, "access": "rw", "reset": 0x00000000},
            "src": {"lsb": 1, "width": 2, "access": "rw", "reset": 0x00000000},
            "twos": {"lsb": 3, "width": 1, "access": "rw", "reset": 0x00000000},
            "tg_mode": {"lsb": 4, "width": 2, "access": "rw", "reset": 0x00000000},
            "clear": {"lsb": 6, "width": 1, "access": "w1p", "reset": 0x00000000},
            "div": {"lsb": 8, "width": 8, "access": "rw", "reset": 0x00000002},
            "phase": {"lsb": 16, "width": 8, "access": "rw", "reset": 0x00000001},
        },
    },
    "FE_TIE": {
        "offset": 0x0C4,
        "ext": False,
        "fields": {
            "code": {"lsb": 0, "width": 12, "access": "rw", "reset": 0x00000800},
            "otr": {"lsb": 16, "width": 1, "access": "rw", "reset": 0x00000000},
        },
    },
    "FE_TG_INC": {
        "offset": 0x0C8,
        "ext": False,
        "fields": {
            "inc": {"lsb": 0, "width": 32, "access": "rw", "reset": 0x36C8B439},
        },
    },
    "FE_STAT": {
        "offset": 0x0CC,
        "ext": False,
        "fields": {
            "last_code": {"lsb": 0, "width": 12, "access": "ro", "reset": 0x00000000},
            "last_otr": {"lsb": 12, "width": 1, "access": "ro", "reset": 0x00000000},
            "otr_seen": {"lsb": 13, "width": 1, "access": "ro", "reset": 0x00000000},
            "count": {"lsb": 16, "width": 16, "access": "ro", "reset": 0x00000000},
        },
    },
    "CAP_CTRL": {
        "offset": 0x0D0,
        "ext": False,
        "fields": {
            "arm": {"lsb": 0, "width": 1, "access": "w1p", "reset": 0x00000000},
            "clear": {"lsb": 1, "width": 1, "access": "w1p", "reset": 0x00000000},
            "len": {"lsb": 16, "width": 15, "access": "rw", "reset": 0x00000000},
        },
    },
    "CAP_STAT": {
        "offset": 0x0D4,
        "ext": False,
        "fields": {
            "busy": {"lsb": 0, "width": 1, "access": "ro", "reset": 0x00000000},
            "done": {"lsb": 1, "width": 1, "access": "ro", "reset": 0x00000000},
            "ovr_seen": {"lsb": 2, "width": 1, "access": "ro", "reset": 0x00000000},
            "depth_aw": {"lsb": 8, "width": 4, "access": "ro", "reset": 0x00000000},
            "count": {"lsb": 16, "width": 15, "access": "ro", "reset": 0x00000000},
        },
    },
    "CAP_ADDR": {
        "offset": 0x0D8,
        "ext": True,
        "fields": {
            "index": {"lsb": 0, "width": 16, "access": "rw", "reset": 0x00000000},
        },
    },
    "CAP_DATA": {
        "offset": 0x0DC,
        "ext": True,
        "fields": {
            "sample": {"lsb": 0, "width": 12, "access": "ro", "reset": 0x00000000},
            "ovr": {"lsb": 12, "width": 1, "access": "ro", "reset": 0x00000000},
        },
    },
    "DDC": {
        "offset": 0x0E0,
        "ext": False,
        "fields": {
            "n_ch": {"lsb": 0, "width": 4, "access": "rw", "reset": 0x00000001},
            "k": {"lsb": 8, "width": 4, "access": "ro", "reset": 0x00000000},
        },
    },
    "DDC_CH_STEP": {
        "offset": 0x0E4,
        "ext": False,
        "fields": {
            "step": {"lsb": 0, "width": 32, "access": "rw", "reset": 0x00000000},
        },
    },
    "FFT": {
        "offset": 0x0E8,
        "ext": False,
        "fields": {
            "enable": {"lsb": 0, "width": 1, "access": "rw", "reset": 0x00000000},
            "hann": {"lsb": 1, "width": 1, "access": "rw", "reset": 0x00000000},
            "logn": {"lsb": 4, "width": 4, "access": "rw", "reset": 0x00000008},
            "logn_max": {"lsb": 8, "width": 4, "access": "ro", "reset": 0x00000000},
        },
    },
    "FFT_BINS": {
        "offset": 0x0EC,
        "ext": False,
        "fields": {
            "first": {"lsb": 0, "width": 12, "access": "rw", "reset": 0x00000000},
            "n": {"lsb": 16, "width": 13, "access": "rw", "reset": 0x00000000},
        },
    },
}
