# token 三元组：签发方/受众/密钥。受众取 authed server 自身 URL——RFC 8707
# 资源指示器的最小落法：token 明确声明「只发给这个 server」，别的服务捡到也用不了
ISSUER = "https://auth.demo.lab-book.example"
AUDIENCE = f"http://{HOST}:{PORT_AUTH}"
# RFC 7518 §3.2：HS256 密钥下限 32 字节，PyJWT 对短密钥实发
# InsecureKeyLengthWarning（ch14-inspect-shortkey.txt 补档实测）——演示密钥同样按生产口径给足长度；
# 且演示密钥必须明示不可用于生产：对称算法的密钥就是信任本身
DEMO_HS_SECRET = "demo-hs256-secret-0123456789abcdef-0123456789abcdef"

# 服务形态经环境变量拿公钥 PEM（编排形态=签发方生成密钥对，公钥交给 server）；
# 变量名带 PROBE 前缀，标明这是实验通道，不是 SDK 的配置项
ENV_PUBLIC_PEM = "AUTH_PROBE_PUBLIC_PEM"