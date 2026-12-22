// 定义你的水泵控制引脚
const int pumpVoltagePin = 5;  // PWM (调节速度，尚未实装，感觉用不到)
const int pumpEnablePin = 6;   // 开关引脚 (假设 LOW 打开，HIGH 关闭)
const int pumpDirPin = 7;      // 方向引脚
const int pumptap = 12;        // 脚踏开关输入引脚
const int buzzerPin = 3 ;      // 无源蜂鸣器
const int ledPin = 4;          // LED 使用 D4

//电脑提示音参数
const unsigned int buzzerFrequency = 500; //电脑音频Hz
const unsigned long buzzerOnTime = 30;     // 每声持续时间，ms
const unsigned long buzzerOffTime = 35;    // 两声间隔，ms
const byte buzzerBeepCount = 3;            // “滴滴滴”三声

bool buzzerSequenceActive = false;
bool buzzerIsOn = false;
byte buzzerCurrentCount = 0;
unsigned long buzzerPhaseEndTime = 0;

// 非阻塞计时器变量
unsigned long pumpEndTime = 0;
bool isPumping = false;

// 脚踏触发后先通知电脑播放提示音，300 ms 后再按原模式给水
unsigned long pedalRewardStartTime = 0;
bool pedalRewardPending = false;

// 🌟 新增：脚踏边沿检测变量
bool lastTapState = LOW;

void setup() {
  Serial.begin(115200);

  // 初始化水泵引脚
  pinMode(pumpVoltagePin, OUTPUT);
  pinMode(pumpEnablePin, OUTPUT);
  pinMode(pumpDirPin, OUTPUT);
  pinMode(pumptap, INPUT);      // 脚踏开关：输入模式


  // 默认关闭水泵 (假设 HIGH 为关)
  digitalWrite(pumpEnablePin, HIGH);
  analogWrite(pumpVoltagePin, 98); // 设置转速满
  digitalWrite(pumpDirPin, LOW);    // 正向

  // 🌟 核心：把 Arduino Uno 的 8, 9, 10, 11 引脚设为输出模式
  // 它们对应底层寄存器 PORTB 的最低 4 位。
  // 这几根线用来连到 SpikeGadgets 的 Digital IN！
  DDRB = DDRB | B00001111; 
  PORTB = PORTB & B11110000; // 初始电平全部拉低


  //初始化蜂鸣器
  pinMode(buzzerPin,OUTPUT);
  noTone(buzzerPin);     //确保启动时不响
  digitalWrite(buzzerPin, LOW);

  //初始化LED
  pinMode(ledPin, OUTPUT);
  digitalWrite(ledPin, LOW);  // 初始灭灯
}

void startBuzzerSequence() {
  buzzerSequenceActive = true;
  buzzerIsOn = true;
  buzzerCurrentCount = 1;

  tone(buzzerPin, buzzerFrequency);
  digitalWrite(ledPin, HIGH);  // 蜂鸣器第一声响时亮灯
  buzzerPhaseEndTime = millis() + buzzerOnTime;
}

//新增
void updateBuzzerSequence() {
  if (!buzzerSequenceActive) return;

  if ((long)(millis() - buzzerPhaseEndTime) < 0) return;

  if (buzzerIsOn) {
    // 当前这一声结束
    noTone(buzzerPin);
    digitalWrite(buzzerPin, LOW); // 明确拉低，保证静音
    digitalWrite(ledPin, LOW);    // 每声结束时灭灯
    buzzerIsOn = false;

    if (buzzerCurrentCount >= buzzerBeepCount) {
      buzzerSequenceActive = false;  // 三声已完成
    } else {
      buzzerPhaseEndTime = millis() + buzzerOffTime;
    }
  } else {
    // 静音间隔结束，开始下一声
    buzzerCurrentCount++;
    tone(buzzerPin, buzzerFrequency);
    digitalWrite(ledPin, HIGH);  // 下一声响时亮灯
    buzzerIsOn = true;
    buzzerPhaseEndTime = millis() + buzzerOnTime;
  }
}



void loop() {
  // 1. 极速读取串口数据
  if (Serial.available() > 0) {
    byte cmd = Serial.read();

    // =====================================
    // 极速通道 (TTL Markers)
    // =====================================
    if (cmd >= 0 && cmd <= 127) {
      // 一行代码，直接把这个数字投射到 8, 9, 10, 11 四根引脚上！
      // 耗时：62 纳秒！
      //Note: Will only use 1-7 as task event encoder. Value between 8 and 127 will be invalid. 
      PORTB = (PORTB & B11110000) | (cmd & B00000111);
      delayMicroseconds(1);
      PORTB |= B00001000;    //Note: Pin 11 for strobe control switch, 1 ms. 
      delayMicroseconds(1000);
      PORTB &= B11110111;
    }


    // =====================================
    // 参数通道 (Pump Control)
    // =====================================
    else if (cmd == 128) { // 128: Reward 正常给水
      pedalRewardPending = false; // 手动命令优先，取消等待中的脚踏给水
      // 等待后面跟着的 2 个字节的参数 (持续时间)
      while (Serial.available() < 3) { /* 死等几微秒 */ }
      byte highByte = Serial.read();
      byte lowByte = Serial.read();
      byte speed = Serial.read(); // 新增：读取转速 (0=0V, 255=5V)

      // 拼凑出我们要的毫秒数
      unsigned int duration = (highByte << 8) | lowByte;

      // 电脑给出 reward 时，同步播放“滴滴滴”
      startBuzzerSequence();

      // 开启水泵 (非阻塞！)
      //analogWrite(pumpVoltagePin, speed); // 1. 设置转速 (0-5V)
      digitalWrite(pumpDirPin, LOW);      // 2. 顺时针 (正向)
      digitalWrite(pumpEnablePin, LOW);   // 3. 开启水泵
      pumpEndTime = millis() + duration;
      isPumping = true;
    }

    else if (cmd == 129) { // 129: Drain 排水
      pedalRewardPending = false;
      while (Serial.available() < 3) {}
      byte high = Serial.read();
      byte low = Serial.read();
      byte speed = Serial.read(); // 读取转速
      unsigned int duration = (high << 8) | low;

      // 反向水泵
      //analogWrite(pumpVoltagePin, speed); // 1. 设置转速 (0-5V)
      digitalWrite(pumpDirPin, HIGH);     // 2. 逆时针 (反向)
      digitalWrite(pumpEnablePin, LOW);   // 3. 开启水泵
      pumpEndTime = millis() + duration;
      isPumping = true;
    }

    else if (cmd == 130) { // 130: 紧急停止
      pedalRewardPending = false;
      digitalWrite(pumpEnablePin, HIGH);  // 关闭使能
      //analogWrite(pumpVoltagePin, 0);     // 建议停机时把电压也降到 0
      isPumping = false;
    }
  }

   updateBuzzerSequence();

  // 2. 🌟 非阻塞检查：水泵是否到时间该关了？
  // 因为没有用 delay()，所以在这个检查期间，Arduino 可以随时回去接收 TTL 信号！
  if (isPumping && millis() >= pumpEndTime) {
    digitalWrite(pumpEnablePin, HIGH); // 关水泵
    //analogWrite(pumpVoltagePin, 0);    // 转速归零 (可选，更安全)
    digitalWrite(pumpDirPin, LOW);     // 恢复正向
    isPumping = false;
  }

  // 脚踏提示音开始 300 ms 后，按原来的参数给水 300 ms
  if (pedalRewardPending && (long)(millis() - pedalRewardStartTime) >= 0) {
    pedalRewardPending = false;
    if (!isPumping) {
      digitalWrite(pumpDirPin, LOW);
      digitalWrite(pumpEnablePin, LOW);
      pumpEndTime = millis() + 300;
      isPumping = true;
    }
  }

  // 3. 🌟 脚踏开关：上升沿触发，先响三声，0.3s 后单次出水 0.3s
  bool currentTapState = digitalRead(pumptap);
  if (currentTapState == HIGH && lastTapState == LOW) {
    if (!isPumping && !pedalRewardPending) {
      Serial.println("Pressed");
      startBuzzerSequence();      // Arduino 同时发出“滴滴滴”三声

      pedalRewardStartTime = millis() + 300;  //原有300ms后给水
      pedalRewardPending = true;
    }
  }
  lastTapState = currentTapState;
}
