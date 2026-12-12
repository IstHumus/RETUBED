using UnityEngine;

namespace PortTest
{
    // Desktop free-fly camera for looking around a loaded level without the VR rig.
    // Right mouse = look, WASD/QE = move, Shift = fast. Uses the legacy Input Manager ("Both" input handling).
    public class FlyCamera : MonoBehaviour
    {
        public float speed = 3f;
        float yaw, pitch;

        void OnEnable() { var e = transform.eulerAngles; yaw = e.y; pitch = e.x; }

        void Update()
        {
            if (Input.GetMouseButton(1))
            {
                yaw += Input.GetAxis("Mouse X") * 3f;
                pitch = Mathf.Clamp(pitch - Input.GetAxis("Mouse Y") * 3f, -89f, 89f);
                transform.rotation = Quaternion.Euler(pitch, yaw, 0f);
            }
            var v = new Vector3((Input.GetKey(KeyCode.D) ? 1 : 0) - (Input.GetKey(KeyCode.A) ? 1 : 0),
                                (Input.GetKey(KeyCode.E) ? 1 : 0) - (Input.GetKey(KeyCode.Q) ? 1 : 0),
                                (Input.GetKey(KeyCode.W) ? 1 : 0) - (Input.GetKey(KeyCode.S) ? 1 : 0));
            transform.position += transform.TransformDirection(v) * speed * (Input.GetKey(KeyCode.LeftShift) ? 4f : 1f) * Time.unscaledDeltaTime;
        }
    }
}
