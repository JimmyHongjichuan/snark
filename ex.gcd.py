def ex_gcd(a, n):
    p =n
    x2 = 1
    y2 = 0
    x1 = 0
    y1 = 1
    x = 0
    y = 1
    r = a % n
    q = a // n
    while r != 0:
        x = x2 - q * x1
        y = y2 - q * y1
        x2 = x1
        y2 = y1
        x1 = x
        y1 = y
        a = n
        n = r
        r = a % n
        q = a // n
    if x<0:
        return x+p
    else:
        return x


if __name__ == "__main__":
    res = ex_gcd(57, 257)
    print("res:", res)
