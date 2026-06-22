function login(username, password) {
  const sql =
    "SELECT * FROM users WHERE username = '" +
    username +
    "' AND password = '" +
    password +
    "'";

  console.log("password:", password);

  return db.query(sql);
}
